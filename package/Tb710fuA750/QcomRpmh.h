/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/* Copied cleanly from UniXNU/UniXNU-sheng package/QcomRpmh.h. */
#ifndef QCOM_RPMH_H
#define QCOM_RPMH_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

#define QCOM_CMD_DB_MAGIC 0x0c0330dbu
#define QCOM_RPMH_MAX_LEVELS 16u

typedef struct {
    uint32_t address;
    uint16_t levels[QCOM_RPMH_MAX_LEVELS];
    unsigned level_count;
} QcomRpmhResource;

enum {
    QcomRpmhOk = 0,
    QcomRpmhNoDb = -1,
    QcomRpmhMissing = -2,
    QcomRpmhCorrupt = -3,
    QcomRpmhNoLevel = -4,
    QcomRpmhArgument = -5
};

int qcom_cmd_db_find(const uint8_t *db, size_t bytes, const char *name, QcomRpmhResource *out);
int qcom_rpmh_level_index(const QcomRpmhResource *r, uint32_t level, uint32_t *index);

typedef struct { uint32_t offset, value; } QcomRpmhWrite;

typedef struct {
    uint32_t tcs_stride, cmd_stride, irq_status, irq_clear, wait_for_cmpl, control, status, cmd_enable, cmd_msgid, cmd_addr, cmd_data;
} QcomRscLayout;

QcomRscLayout qcom_rsc_layout(uint32_t drv_id);
unsigned qcom_rpmh_active_request(const QcomRscLayout *l, unsigned tcs, const uint32_t *addresses,
                                  const uint32_t *values, unsigned count, QcomRpmhWrite *writes, unsigned capacity);
unsigned qcom_rpmh_finish(const QcomRscLayout *l, unsigned tcs, QcomRpmhWrite *writes, unsigned capacity);

#ifdef __cplusplus
}
#endif
#endif
