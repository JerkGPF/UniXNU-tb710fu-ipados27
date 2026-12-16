// SPDX-License-Identifier: MIT
// Read-only VFS shell verbs for the TB710FU CDC console (ls/cat/stat/tail).
// Ported from UniXNU-tb710fu package/BootWatchdogPolicy.c (same XNU revision,
// ac9718f). These run inside cdc_worker, a kernel thread whose
// vfs_context_current() has no BSD uthread behind it, so every call passes
// vfs_context_kernel() explicitly.
//
// Only one worker calls these, so the transfer buffers are plain file static
// arrays: fewer symbols to depend on, and no failure path that could leak.
#include <sys/param.h>
#include <sys/systm.h>
#include <sys/proc.h>
#include <sys/sysproto.h>
#include <sys/fcntl.h>
#include <sys/stat.h>
#include <sys/vnode.h>
#include <sys/vnode_if.h>
#include <sys/uio.h>
#include <sys/dirent.h>
#include <pexpert/pexpert.h>

/* vnode_if.h keeps this behind XNU_KERNEL_PRIVATE; a second identical
 * prototype costs nothing and keeps this file compiling if the record ever
 * drops the define. */
extern errno_t VNOP_READDIR(vnode_t, struct uio *, int, int *, int *,
                            vfs_context_t);

#define TB710FU_SHELL_PATH_MAX 256
#define TB710FU_SHELL_LS_BYTES 5120
#define TB710FU_SHELL_LS_ENTRIES 96
#define TB710FU_SHELL_CAT_BYTES 4096
#define TB710FU_SHELL_TAIL_BYTES 8192

static uint8_t gShellLsBuf[TB710FU_SHELL_LS_BYTES];
/* cat and tail share one buffer: one worker drives both verbs and neither is
 * re-entrant. The extra 512 bytes are the read window tail can overshoot by
 * after it aligns its offset down to a sector. */
static char gShellCatBuf[TB710FU_SHELL_TAIL_BYTES + 512];

static int
shell_contains(const char *haystack, const char *needle)
{
    const size_t length = strlen(needle);
    if (length == 0) return 1;
    for (; *haystack; ++haystack) {
        size_t i = 0;
        while (i < length && haystack[i] == needle[i]) ++i;
        if (i == length) return 1;
    }
    return 0;
}

static const char *
shell_type(enum vtype type)
{
    switch (type) {
    case VREG: return "reg";
    case VDIR: return "dir";
    case VLNK: return "lnk";
    case VBLK: return "blk";
    case VCHR: return "chr";
    case VSOCK: return "sock";
    case VFIFO: return "fifo";
    case VSTR: return "str";
    case VCPLX: return "cplx";
    case VBAD: return "bad";
    default: return "non";
    }
}

/* Resolves an absolute path to a vnode with an iocount held. The caller owns
 * vnode_put() on success and nothing on failure. */
static int
shell_lookup(const char *path, vnode_t *vpp, vfs_context_t *ctxp)
{
    *vpp = NULL;
    if (path == NULL || path[0] != '/') {
        printf("TB710FU SHELL: an absolute path is required\n");
        return EINVAL;
    }
    if (strlen(path) >= TB710FU_SHELL_PATH_MAX) {
        printf("TB710FU SHELL: path too long (max %d)\n", TB710FU_SHELL_PATH_MAX - 1);
        return ENAMETOOLONG;
    }
    *ctxp = vfs_context_kernel();
    errno_t error = vnode_lookup(path, 0, vpp, *ctxp);
    if (error != 0 || *vpp == NULL) {
        *vpp = NULL;
        printf("TB710FU SHELL: lookup %s -> %d\n", path, (int)error);
        return error != 0 ? (int)error : ENOENT;
    }
    return 0;
}

/* Splits "<path> [filter]" into the path and an optional name substring. */
static int
shell_split(const char *args, const char *what, char *path, size_t path_size,
            char *extra, size_t extra_size)
{
    const char *space;
    size_t length;
    if (extra && extra_size) extra[0] = '\0';
    if (args == NULL || args[0] == '\0') {
        printf("TB710FU %s: needs an absolute path\n", what);
        return EINVAL;
    }
    space = strchr(args, ' ');
    length = space ? (size_t)(space - args) : strlen(args);
    if (length >= path_size) {
        printf("TB710FU %s: path too long (max %u)\n", what, (unsigned)path_size - 1u);
        return ENAMETOOLONG;
    }
    memcpy(path, args, length);
    path[length] = '\0';
    if (space && extra && extra_size) {
        strlcpy(extra, space + 1, extra_size);
    }
    return 0;
}

/* VNOP_READDIR into one bounded transfer buffer. An optional substring filter
 * keeps a crash-report directory usable without listing every entry. */
int
tb710fu_shell_ls(const char *args)
{
    char path[TB710FU_SHELL_PATH_MAX];
    char filter[64];
    const unsigned header = (unsigned)(sizeof(struct dirent) -
                                       sizeof(((struct dirent *)0)->d_name));
    vnode_t vp = NULL;
    vfs_context_t ctx = NULL;
    uio_t uio;
    int eofflag = 0, numdirent = 0;
    user_ssize_t resid;
    unsigned used, offset = 0, count = 0;
    int error = shell_split(args, "LS", path, sizeof(path), filter, sizeof(filter));
    if (error) return error;
    error = shell_lookup(path, &vp, &ctx);
    if (error) return error;
    if (!vnode_isdir(vp)) {
        printf("TB710FU LS: %s is not a directory (%s)\n", path, shell_type(vnode_vtype(vp)));
        vnode_put(vp);
        return ENOTDIR;
    }
    uio = uio_create(1, 0, UIO_SYSSPACE, UIO_READ);
    if (uio == NULL) {
        vnode_put(vp);
        printf("TB710FU LS: %s uio_create failed\n", path);
        return ENOMEM;
    }
    (void)uio_addiov(uio, (user_addr_t)(uintptr_t)gShellLsBuf, sizeof(gShellLsBuf));
    error = (int)VNOP_READDIR(vp, uio, 0, &eofflag, &numdirent, ctx);
    resid = uio_resid(uio);
    uio_free(uio);
    vnode_put(vp);
    if (error != 0 || resid < 0) {
        printf("TB710FU LS: %s readdir -> %d\n", path, error);
        return error != 0 ? error : EIO;
    }
    used = (unsigned)(sizeof(gShellLsBuf) - (size_t)resid);
    while (offset + header + 1u <= used) {
        struct dirent *entry = (struct dirent *)(void *)(gShellLsBuf + offset);
        char name[sizeof(((struct dirent *)0)->d_name)];
        if (entry->d_reclen < header + 1u || entry->d_reclen > used - offset ||
            entry->d_namlen + 1u > entry->d_reclen - header) {
            printf("TB710FU LS: %s malformed entry at %u (reclen=%u namlen=%u)\n",
                   path, offset, (unsigned)entry->d_reclen, (unsigned)entry->d_namlen);
            break;
        }
        if (count >= TB710FU_SHELL_LS_ENTRIES) {
            printf("TB710FU LS: %s truncated after %u entries\n", path,
                   (unsigned)TB710FU_SHELL_LS_ENTRIES);
            break;
        }
        memcpy(name, entry->d_name, entry->d_namlen);
        name[entry->d_namlen] = '\0';
        if (filter[0] == '\0' || shell_contains(name, filter)) {
            printf("TB710FU LS: %c %s\n",
                   entry->d_type == DT_DIR ? 'd' :
                   entry->d_type == DT_REG ? '-' :
                   entry->d_type == DT_LNK ? 'l' : '?', name);
            ++count;
        }
        offset += entry->d_reclen;
    }
    if (!eofflag && count < TB710FU_SHELL_LS_ENTRIES) {
        printf("TB710FU LS: %s more entries not shown\n", path);
    }
    printf("TB710FU LS: %s entries=%u eof=%d\n", path, count, eofflag);
    return 0;
}

/* Up to 4096 bytes of a regular file starting at an optional offset:
 * "<path> [offset]". Printable bytes pass through, newlines/tabs are
 * literal, everything else becomes \xNN so binary data cannot swallow the
 * transcript. Chunked reads let a large crash report be read over CDC. */
int
tb710fu_shell_cat(const char *args)
{
    static const char hex[] = "0123456789abcdef";
    char path[TB710FU_SHELL_PATH_MAX];
    const char *space;
    uint64_t offset = 0;
    vnode_t vp = NULL;
    vfs_context_t ctx = NULL;
    int resid = 0;
    int bytes, i;
    char text[128];
    unsigned used = 0;
    int error = shell_split(args, "CAT", path, sizeof(path), NULL, 0);
    if (error) return error;
    space = strchr(args, ' ');
    if (space) {
        const char *p = space + 1;
        while (*p >= '0' && *p <= '9') {
            if (offset <= (1ull << 40)) offset = offset * 10ull + (uint64_t)(*p - '0');
            ++p;
        }
    }
    error = shell_lookup(path, &vp, &ctx);
    if (error) return error;
    if (!vnode_isreg(vp)) {
        printf("TB710FU CAT: %s is not a regular file (%s)\n", path, shell_type(vnode_vtype(vp)));
        vnode_put(vp);
        return EINVAL;
    }
    error = vn_rdwr(UIO_READ, vp, (caddr_t)gShellCatBuf, TB710FU_SHELL_CAT_BYTES, (off_t)offset,
                    UIO_SYSSPACE, IO_NODELOCKED, vfs_context_ucred(ctx), &resid, kernproc);
    vnode_put(vp);
    if (error != 0 || resid < 0) {
        printf("TB710FU CAT: %s read -> %d\n", path, error);
        return error != 0 ? error : EIO;
    }
    bytes = (int)TB710FU_SHELL_CAT_BYTES - resid;
    printf("TB710FU CAT: begin %s offset=%llu\n", path, (unsigned long long)offset);
    for (i = 0; i < bytes; ++i) {
        char piece[4];
        unsigned count = 0;
        const char ch = gShellCatBuf[i];
        if (ch == '\n' || ch == '\t') {
            piece[count++] = ch;
        } else if (ch == '\\') {
            piece[count++] = '\\';
            piece[count++] = '\\';
        } else if (ch >= 0x20 && ch < 0x7f) {
            piece[count++] = ch;
        } else {
            piece[count++] = '\\';
            piece[count++] = 'x';
            piece[count++] = hex[((unsigned)ch >> 4) & 0xfu];
            piece[count++] = hex[(unsigned)ch & 0xfu];
        }
        if (used + count >= sizeof(text)) {
            text[used] = '\0';
            printf("%s", text);
            used = 0;
        }
        memcpy(text + used, piece, count);
        used += count;
    }
    if (used) {
        text[used] = '\0';
        printf("%s", text);
    }
    if (bytes > 0 && gShellCatBuf[bytes - 1] != '\n') printf("\n");
    printf("TB710FU CAT: %s offset=%llu bytes=%d resid=%d next=%llu\n", path,
           (unsigned long long)offset, bytes, (int)resid,
           (unsigned long long)(offset + (uint64_t)bytes));
    return bytes;
}

/* Last TB710FU_SHELL_TAIL_BYTES bytes of a regular file, or the last <bytes>
 * when the argument ends with a decimal count. Appended logs run to megabytes
 * and the newest part carries the decision. Offsets are aligned down to 512
 * bytes so one read serves the whole tail. */
int
tb710fu_shell_tail(const char *args)
{
    char path[TB710FU_SHELL_PATH_MAX];
    size_t want = TB710FU_SHELL_TAIL_BYTES;
    size_t length = args ? strlen(args) : 0u;
    size_t digits = 0u;
    vnode_t vp = NULL;
    vfs_context_t ctx = NULL;
    struct vnode_attr va;
    off_t size, offset;
    size_t span;
    int resid = 0, bytes;
    char text[192];
    unsigned used = 0, lines = 0;
    int i, error;
    while (length > 0u && args[length - 1u] == ' ') --length;
    while (digits < length && args[length - 1u - digits] >= '0' &&
           args[length - 1u - digits] <= '9') {
        ++digits;
    }
    if (digits > 0u && digits < length && args[length - 1u - digits] == ' ') {
        size_t path_length = length - 1u - digits;
        unsigned long long count = 0;
        while (path_length > 0u && args[path_length - 1u] == ' ') --path_length;
        for (size_t j = length - digits; j < length; ++j) {
            if (count > 1024u) break;
            count = count * 10u + (unsigned long long)(args[j] - '0');
        }
        if (count >= 256u && count <= TB710FU_SHELL_TAIL_BYTES) want = (size_t)count;
        if (path_length == 0u || length - 1u - digits >= sizeof(path)) {
            printf("TB710FU TAIL: needs an absolute path\n");
            return EINVAL;
        }
        memcpy(path, args, path_length);
        path[path_length] = '\0';
    } else {
        if (length == 0u) {
            printf("TB710FU TAIL: needs an absolute path\n");
            return EINVAL;
        }
        if (length >= sizeof(path)) {
            printf("TB710FU TAIL: path too long (max %d)\n", (int)sizeof(path) - 1);
            return ENAMETOOLONG;
        }
        memcpy(path, args, length);
        path[length] = '\0';
    }
    error = shell_lookup(path, &vp, &ctx);
    if (error) return error;
    if (!vnode_isreg(vp)) {
        printf("TB710FU TAIL: %s is not a regular file (%s)\n", path, shell_type(vnode_vtype(vp)));
        vnode_put(vp);
        return EINVAL;
    }
    VATTR_INIT(&va);
    VATTR_WANTED(&va, va_data_size);
    error = vnode_getattr(vp, &va, ctx);
    if (error != 0) {
        printf("TB710FU TAIL: %s getattr -> %d\n", path, (int)error);
        vnode_put(vp);
        return error;
    }
    size = (off_t)va.va_data_size;
    offset = size > (off_t)want ? size - (off_t)want : 0;
    offset &= ~(off_t)511;
    span = (size_t)(size - offset) < sizeof(gShellCatBuf) ? (size_t)(size - offset) : sizeof(gShellCatBuf);
    error = vn_rdwr(UIO_READ, vp, (caddr_t)gShellCatBuf, (int)span, offset,
                    UIO_SYSSPACE, IO_NODELOCKED, vfs_context_ucred(ctx), &resid, kernproc);
    vnode_put(vp);
    if (error != 0 || resid < 0) {
        printf("TB710FU TAIL: %s read -> %d\n", path, error);
        return error != 0 ? error : EIO;
    }
    bytes = (int)span - resid;
    printf("TB710FU TAIL: begin %s size=%lld offset=%lld span=%d\n", path,
           (long long)size, (long long)offset, bytes);
    for (i = 0; i < bytes; ++i) {
        const char ch = gShellCatBuf[i];
        char piece[4];
        unsigned count = 0;
        if (ch == '\n' || ch == '\t') {
            piece[count++] = ch;
        } else if (ch == '\\') {
            piece[count++] = '\\';
            piece[count++] = '\\';
        } else if (ch >= 0x20 && ch < 0x7f) {
            piece[count++] = ch;
        } else {
            static const char hex[] = "0123456789abcdef";
            piece[count++] = '\\';
            piece[count++] = 'x';
            piece[count++] = hex[((unsigned)ch >> 4) & 0xfu];
            piece[count++] = hex[(unsigned)ch & 0xfu];
        }
        if (used + count >= sizeof(text)) {
            text[used] = '\0';
            printf("%s", text);
            used = 0;
        }
        memcpy(text + used, piece, count);
        used += count;
        if (ch == '\n') ++lines;
    }
    if (used) {
        text[used] = '\0';
        printf("%s", text);
    }
    if (bytes > 0 && gShellCatBuf[bytes - 1] != '\n') printf("\n");
    printf("TB710FU TAIL: %s bytes=%d lines=%u\n", path, bytes, lines);
    return bytes;
}

/* size/mode/uid/gid/type without opening the file. */
int
tb710fu_shell_stat(const char *path)
{
    vnode_t vp = NULL;
    vfs_context_t ctx = NULL;
    struct vnode_attr va;
    int error = shell_lookup(path, &vp, &ctx);
    if (error) return error;
    VATTR_INIT(&va);
    VATTR_WANTED(&va, va_type);
    VATTR_WANTED(&va, va_mode);
    VATTR_WANTED(&va, va_uid);
    VATTR_WANTED(&va, va_gid);
    VATTR_WANTED(&va, va_data_size);
    VATTR_WANTED(&va, va_nlink);
    VATTR_WANTED(&va, va_fsid);
    VATTR_WANTED(&va, va_fileid);
    error = vnode_getattr(vp, &va, ctx);
    vnode_put(vp);
    if (error != 0) {
        printf("TB710FU STAT: %s getattr -> %d\n", path, (int)error);
        return error;
    }
    printf("TB710FU STAT: %s type=%s mode=%04o uid=%u gid=%u size=%llu "
           "nlink=%llu fsid=%08x fileid=%llu\n",
           path, shell_type(va.va_type), (unsigned)(va.va_mode & 07777u),
           (unsigned)va.va_uid, (unsigned)va.va_gid,
           (unsigned long long)va.va_data_size, (unsigned long long)va.va_nlink,
           (unsigned)va.va_fsid, (unsigned long long)va.va_fileid);
    return 0;
}
