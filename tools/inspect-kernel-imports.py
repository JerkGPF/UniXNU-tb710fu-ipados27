#!/usr/bin/env python3
"""List the chained-fixup import entries of a Mach-O kernel image.

    ./tools/inspect-kernel-imports.py <mach-o>

The prelinker (kits/XnuPrelink/kc_image.py) refuses any image whose
LC_DYLD_CHAINED_FIXUPS header reports a nonzero imports count:

    raise ValueError('Chained fixup imports are not supported')

`nm -u` does not show those entries: it lists U (undefined) symbols, while the
import table can hold weak imports and weak definitions that the linker kept as
bindings. This prints what is actually in the table, so the next iteration knows
which stub to provide instead of guessing.

Exit status: 0 when the table is empty, 1 when it has entries, 2 when the image
could not be parsed (so a workflow step can fail loudly).
"""
import pathlib
import struct
import sys

LC_DYLD_CHAINED_FIXUPS = 0x80000034
MH_MAGIC_64 = 0xFEEDFACF
MH_MAGIC = 0xFEEDFACE

# DYLD_CHAINED_IMPORT formats (dyld_source: mach-o/loader.h)
FMT_PLAIN = 1          # name_offset:23, lib_ordinal:8, weak:1
FMT_ADDEND = 2         # + int32 addend
FMT_ADDEND64 = 3       # name_offset:32, lib_ordinal:16, weak:1, reserved:15, + uint64 addend


def imports_of(data):
    magic, = struct.unpack_from('<I', data, 0)
    if magic == MH_MAGIC_64:
        ncmds, = struct.unpack_from('<I', data,
                                    4 + 4 + 4 + 4)          # cputype,cpusub,filetype,ncmds
        header, ptr_width = 32, 8
    elif magic == MH_MAGIC:
        ncmds, = struct.unpack_from('<I', data, 16)
        header, ptr_width = 28, 4
    else:
        raise ValueError(f'not a Mach-O (magic {magic:#x})')

    off = header
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from('<II', data, off)
        if cmd == LC_DYLD_CHAINED_FIXUPS:
            dataoff, datasize = struct.unpack_from('<II', data, off + 8)
            (version, starts_off, imports_off, symbols_off,
             count, ifmt, sfmt) = struct.unpack_from('<7I', data, dataoff)

            # symbols format 0 = zlib-compressed pool, 1 = uncompressed.
            # Without this the names print as mojibake (learned the hard way).
            pool = data[dataoff + symbols_off:]
            if sfmt == 0:
                import zlib
                try:
                    pool = zlib.decompress(pool)
                except zlib.error:
                    pool = data[dataoff + symbols_off:]   # fall back to raw

            def cstr(base):
                end = pool.index(b'\0', base)
                return pool[base:end].decode('utf-8', 'replace')

            out = []
            step = {FMT_PLAIN: 4, FMT_ADDEND: 8, FMT_ADDEND64: 16}.get(ifmt, 4)
            for i in range(count):
                base = dataoff + imports_off + i * step
                if ifmt == FMT_ADDEND64:
                    # DYLD_CHAINED_IMPORT_ADDEND64: name_offset:32, lib_ordinal:16,
                    # weak:1, reserved:15, then uint64 addend.
                    name_off, = struct.unpack_from('<I', data, base)
                    lib_word, = struct.unpack_from('<H', data, base + 4)
                    lib = lib_word & 0xFF
                    weak = bool(lib_word & 0x8000)
                else:
                    word, = struct.unpack_from('<I', data, base)
                    name_off = word & 0xFFFFFF
                    lib = (word >> 24) & 0xFF
                    weak = bool(word & 0x80000000)
                out.append({'index': i, 'name': cstr(name_off),
                            'lib_ordinal': lib, 'weak': weak, 'format': ifmt})
            return out, (version, count, ifmt, sfmt, datasize)
        off += cmdsize
    return [], None


def main():
    if len(sys.argv) != 2:
        sys.exit('usage: inspect-kernel-imports.py <mach-o>')
    path = pathlib.Path(sys.argv[1])
    if not path.is_file():
        print(f'{path}: not found')
        return 2
    data = path.read_bytes()
    try:
        entries, header = imports_of(data)
    except Exception as e:                        # noqa: BLE001 - report, never crash
        print(f'{path.name}: cannot parse ({e})')
        return 2

    size_mib = len(data) / 2**20
    if header is None:
        print(f'{path.name}: {size_mib:.2f} MiB, no LC_DYLD_CHAINED_FIXUPS (prelinker sees no imports)')
        return 0

    version, count, ifmt, sfmt, datasize = header
    print(f'{path.name}: {size_mib:.2f} MiB')
    print(f'  chained fixups: version {version}, imports {count}, format {ifmt}, '
          f'symbols format {sfmt}, table {datasize} B')
    if not entries:
        print('  imports: none - the prelinker will accept this image')
        return 0

    print(f'  {count} import entries (each one is why prelink refuses):')
    for e in entries:
        flag = ' weak' if e['weak'] else ''
        print(f"    [{e['index']:3}] ordinal {e['lib_ordinal']:3}{flag}  {e['name']}")
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
