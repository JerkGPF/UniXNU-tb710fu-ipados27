/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/* WCN7850 PMU rail provider for TB710FU: the RPMH half.
 *
 * Only the portable, testable part lives here: given the command database bytes and a small
 * set of callbacks, resolve every board rail and produce the RPMH writes that enable it. The
 * kernel side (mapping the TCS block, issuing the writes) stays in Tb710fuWifiPcie.cpp, so the
 * whole lookup + encode path can be exercised on the host without XNU.
 *
 * The RPMH transaction helpers are CdcQcomRpmh.h verbatim, the same ones the USB CDC transport
 * uses on this board.
 */
#include "Tb710fuWcnPmu.h"

#include "CdcQcomRpmh.h"

/* cmd-db gives one base address per resource. RPMH voltage resources put the level, the
 * enable bit and the mode at base, base+4 and base+8; this is the layout CdcXnu.c already
 * writes for the USB PHY rails. */
#define TB_WCN_LEVEL_OFFSET  0u
#define TB_WCN_ENABLE_OFFSET 4u
#define TB_WCN_MODE_OFFSET   8u

unsigned tb_wcn_resolve(const uint8_t *db, size_t bytes, struct tb_wcn_pmu_state *state)
{
    if (!state) return 0;
    state->rails_found = 0;
    state->rails_enabled = 0;
    state->failed_at = TB_WCN_RAIL_COUNT;

    for (unsigned i = 0; i < TB_WCN_RAIL_COUNT; ++i) {
        struct tb_wcn_rail_result *result = &state->rail[i];
        result->found = 0;
        result->enabled = 0;
        result->address = 0;
        if (!db || !bytes) continue;

        struct tb710fu_cdc_rpmh_resource resource = {0};
        /* The database is what the firmware published for THIS board; nothing is assumed
         * from the device tree beyond the resource name. */
        if (tb710fu_cdc_cmd_db_find(db, bytes, tb_wcn_rails[i].resource, &resource) !=
            TB710FU_CDC_RPMH_OK) {
            if (state->failed_at == TB_WCN_RAIL_COUNT) state->failed_at = i;
            continue;
        }
        if (!resource.address) {
            if (state->failed_at == TB_WCN_RAIL_COUNT) state->failed_at = i;
            continue;
        }
        result->found = 1;
        result->address = resource.address;
        state->rails_found = state->rails_found + 1;
    }
    return state->rails_found;
}

/* Build the RPMH active-only request for one rail: mode, then level, then enable. Returns the
 * number of TCS writes, or 0 when the rail did not resolve. */
unsigned tb_wcn_rail_writes(const struct tb_wcn_pmu_state *state, unsigned index,
                            const struct tb710fu_cdc_rsc_layout *layout, unsigned tcs,
                            struct tb710fu_cdc_rpmh_write *writes, unsigned capacity)
{
    if (!state || !layout || !writes || index >= TB_WCN_RAIL_COUNT) return 0;
    const struct tb_wcn_rail_result *result = &state->rail[index];
    if (!result->found || !result->address) return 0;

    const uint32_t addresses[3] = {
        result->address + TB_WCN_MODE_OFFSET,
        result->address + TB_WCN_LEVEL_OFFSET,
        result->address + TB_WCN_ENABLE_OFFSET,
    };
    const uint32_t values[3] = {
        TB_WCN_REG_MODE_HPM,
        tb_wcn_rails[index].millivolts,
        1u,
    };
    return tb710fu_cdc_rpmh_active_request(layout, tcs, addresses, values, 3u, writes, capacity);
}

unsigned tb_wcn_finish_writes(const struct tb710fu_cdc_rsc_layout *layout, unsigned tcs,
                              struct tb710fu_cdc_rpmh_write *writes, unsigned capacity)
{
    if (!layout || !writes) return 0;
    return tb710fu_cdc_rpmh_finish(layout, tcs, writes, capacity);
}
