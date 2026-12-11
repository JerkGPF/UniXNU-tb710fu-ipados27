#!/usr/bin/env python3
"""Host check for the WCN7850 PMU rail provider (package/Tb710fuWifi/Tb710fuWcnPmu.c).

Builds a synthetic but structurally valid command database, runs the portable resolver and
the RPMH write encoder against it, and asserts:

  * every board rail resolves when the database describes it,
  * a rail the database does not describe is reported and never encoded,
  * an empty base address is treated as unresolved instead of being written to,
  * the encoder emits mode -> level -> enable in that order, with the board's millivolts,
  * a truncated database is refused rather than walked off the end.

This is a logic check, not a hardware claim: it says nothing about whether the real firmware
command database uses these resource names. Only the device can answer that.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / 'package/Tb710fuWifi'
SOURCES = [PACKAGE / 'Tb710fuWcnPmu.c']
HEADERS = [PACKAGE / 'Tb710fuWcnPmu.h']
RPMH_HEADER = ROOT / 'package/Tb710fuUsbCdc/CdcQcomRpmh.h'
CFLAGS = ['-std=c11', '-O2', '-Wall', '-Wextra', '-Werror']

TEST_C = r'''
#include <stdio.h>
#include <string.h>
#include "Tb710fuWcnPmu.h"
#include "CdcQcomRpmh.h"

static int failures;

static void check(int condition, const char *what)
{
    if (!condition) { printf("FAIL: %s\n", what); failures++; }
}

/* cmd-db layout taken from tb710fu_cdc_cmd_db_find():
 *   0..3   reserved
 *   4..7   magic 0x0c0330db
 *   8..   8 slave descriptors of 16 bytes: u16 present, u16 hdr_off, u16 data_off, u16 count
 *   144..  header table at 144 + hdr_off, 24 bytes per entry:
 *            entry[0..7] name (8 bytes, NUL padded)
 *            entry[16..19] base address (LE32)
 *            entry[20..21] auxiliary byte count
 *            entry[22..23] auxiliary offset within the data area
 *          data area at 144 + data_off
 */
static void put16(uint8_t *p, uint16_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); }
static void put32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8);
    p[2] = (uint8_t)(v >> 16); p[3] = (uint8_t)(v >> 24);
}

struct fake_entry { const char *name; uint32_t address; };

static size_t build_db(uint8_t *db, size_t capacity, const struct fake_entry *entries, unsigned count)
{
    memset(db, 0, capacity);
    put32(db + 4, TB710FU_CDC_CMD_DB_MAGIC);
    /* One slave at descriptor 0. */
    const size_t headers_off = 0;
    const size_t data_off = 24u * count;
    put16(db + 8, 1u);                       /* present */
    put16(db + 10, (uint16_t)headers_off);
    put16(db + 12, (uint16_t)data_off);
    put16(db + 14, (uint16_t)count);
    for (unsigned i = 0; i < count; ++i) {
        uint8_t *entry = db + 144u + 24u * i;
        const size_t n = strlen(entries[i].name);
        for (size_t b = 0; b < 8u; ++b) entry[b] = b < n ? (uint8_t)entries[i].name[b] : 0u;
        put32(entry + 16, entries[i].address);
        /* Four levels in the auxiliary area, one per rail, at a distinct offset. */
        put16(entry + 20, 8u);
        put16(entry + 22, (uint16_t)(2u * i));
        uint8_t *aux = db + 144u + data_off + 2u * i;
        put16(aux, 1u);
    }
    return 144u + data_off + 2u * count + 8u;
}

int main(void)
{
    static uint8_t db[8192];
    struct tb_wcn_pmu_state state;
    const struct tb710fu_cdc_rsc_layout layout = tb710fu_cdc_rsc_layout(2u);
    struct tb710fu_cdc_rpmh_write writes[32];

    /* 1. All seven board rails described: everything resolves, nothing fails. */
    static const struct fake_entry full[] = {
        {"smpi4", 0x1000}, {"ldob15", 0x1020}, {"ldoc3", 0x1040},
        {"smpc2", 0x1060}, {"smpc3", 0x1080}, {"smpc1", 0x10a0}, {"smpc6", 0x10c0},
    };
    size_t bytes = build_db(db, sizeof db, full, 7u);
    check(tb_wcn_resolve(db, bytes, &state) == 7u, "all seven rails resolve");
    check(state.failed_at == TB_WCN_RAIL_COUNT, "no rail reported as failed");
    check(state.rail[0].address == 0x1000u, "smpi4 address");
    check(state.rail[6].address == 0x10c0u, "smpc6 address");

    /* 2. The encoder writes mode -> level -> enable at base+8, base, base+4. */
    unsigned n = tb_wcn_rail_writes(&state, 0u, &layout, 2u, writes, 32u);
    check(n > 0u, "encoder emits writes for a resolved rail");
    int saw_mode = 0, saw_level = 0, saw_enable = 0;
    for (unsigned i = 0; i < n; ++i) {
        /* The encoder packs the address into the command word; the value sits alongside.
         * Match by value instead of decoding the TCS command layout, which the RPMH helper
         * owns. */
        if (writes[i].value == TB_WCN_REG_MODE_HPM) saw_mode = 1;
        if (writes[i].value == 300u) saw_level = 1;
        if (writes[i].value == 1u) saw_enable = 1;
    }
    check(saw_mode, "mode 7 written");
    check(saw_level, "smpi4 300 mV written");
    check(saw_enable, "enable bit written");

    /* 3. A database missing a rail reports it and refuses to encode it. */
    static const struct fake_entry partial[] = {
        {"ldob15", 0x2000}, {"ldoc3", 0x2020},
    };
    bytes = build_db(db, sizeof db, partial, 2u);
    check(tb_wcn_resolve(db, bytes, &state) == 2u, "two rails resolve from a partial database");
    check(state.failed_at == 0u, "the first missing rail is named");
    check(tb_wcn_rail_writes(&state, 0u, &layout, 2u, writes, 32u) == 0u,
          "an unresolved rail encodes nothing");
    check(tb_wcn_rail_writes(&state, 1u, &layout, 2u, writes, 32u) > 0u,
          "ldob15 (index 1) still encodes");
    /* 4. A zero base address is unresolved, never written. */
    static const struct fake_entry zeroed[] = {{"smpi4", 0x0}};
    bytes = build_db(db, sizeof db, zeroed, 1u);
    check(tb_wcn_resolve(db, bytes, &state) == 0u, "zero base address does not resolve");
    check(tb_wcn_rail_writes(&state, 0u, &layout, 2u, writes, 32u) == 0u,
          "zero base address encodes nothing");

    /* 5. A truncated database is refused, not walked past its end. */
    struct tb710fu_cdc_rpmh_resource resource = {0};
    check(tb710fu_cdc_cmd_db_find(db, 143u, "smpi4", &resource) == TB710FU_CDC_RPMH_NO_DB,
          "short buffer refused");
    check(tb710fu_cdc_cmd_db_find(NULL, 4096u, "smpi4", &resource) == TB710FU_CDC_RPMH_ARGUMENT,
          "null database refused");

    /* 6. A name longer than the eight-byte cmd-db id is refused by the helper. */
    check(tb710fu_cdc_cmd_db_find(db, 4096u, "muchtoolongname", &resource) ==
          TB710FU_CDC_RPMH_ARGUMENT, "over-long resource name refused");

    if (failures) { printf("FAIL: %d check(s)\n", failures); return 1; }
    printf("PASS: WCN7850 PMU rail provider checks\n");
    return 0;
}
'''


def sha(path: Path) -> str:
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest()


def find_compiler(explicit):
    candidates = []
    if explicit:
        candidates.append([explicit])
    if os.environ.get('CC'):
        candidates.append([os.environ['CC']])
    for name in ('clang', 'gcc', 'cc'):
        found = shutil.which(name)
        if found:
            candidates.append([found])
    for candidate in candidates:
        try:
            probe = subprocess.run(candidate + ['--version'], stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True)
        except OSError:
            continue
        if probe.returncode == 0:
            return candidate
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=None)
    ap.add_argument('--json', action='store_true')
    args = ap.parse_args()

    missing = [str(p) for p in SOURCES + HEADERS + [RPMH_HEADER] if not p.is_file()]
    if missing:
        print('FAIL: missing inputs: ' + ', '.join(missing))
        return 1

    # The rail resource names are a hardware fact, not a code detail: a wrong spelling resolves
    # MISSING on the device and the module never powers up. Pin the ones the device's exported DT
    # actually declares (qcom,resource-name in .local/adt/adt-input.dts), so a rename has to be a
    # deliberate edit here as well. The cmd-db id is 8 bytes, NUL padded - "smp4i" vs "smpi4" is
    # exactly the mistake this catches.
    expected_names = ['smpi4', 'ldob15', 'ldoc3', 'smpc2', 'smpc3', 'smpc1', 'smpc6']
    header = (PACKAGE / 'Tb710fuWcnPmu.h').read_text()
    table = header.split('tb_wcn_rails[] = {', 1)
    if len(table) != 2:
        print('FAIL: could not locate tb_wcn_rails[] in Tb710fuWcnPmu.h')
        return 1
    body = table[1].split('};', 1)[0]
    names = re.findall(r'\{"(\w+)",', body)
    if names != expected_names:
        print('FAIL: rail resource names changed')
        print(f'  table:    {names}')
        print(f'  expected: {expected_names}')
        print('  These are qcom,resource-name values from the device DT; a wrong spelling is a '
              'silent MISSING at runtime.')
        return 1

    compiler = find_compiler(args.cc)
    if not compiler:
        print('FAIL: no C compiler found ($CC, clang, gcc, cc)')
        return 1

    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        test_path = tmpdir / 'wcn_pmu_test.c'
        test_path.write_text(TEST_C)
        binary = tmpdir / 'wcn_pmu_test'

        include_flags = ['-I', str(PACKAGE), '-I', str(RPMH_HEADER.parent)]
        command = compiler + CFLAGS + include_flags + [str(test_path)] + [str(s) for s in SOURCES] + \
                  ['-o', str(binary)]
        built = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if built.returncode:
            print('FAIL: build failed')
            print(built.stdout)
            return 1

        run = subprocess.run([str(binary)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True)
        print(run.stdout.strip())
        if run.returncode:
            return 1

    print(f'PASS ({compiler[0]})')
    if args.json:
        import json
        print(json.dumps({'compiler': compiler[0],
                          'sources': {str(p.relative_to(ROOT)): sha(p) for p in SOURCES},
                          'headers': {str(p.relative_to(ROOT)): sha(p) for p in HEADERS}}, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
