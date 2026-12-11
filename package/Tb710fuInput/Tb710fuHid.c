/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/* See Tb710fuHid.h for the layouts this implements. */

#include "Tb710fuHid.h"

#include <string.h>

#define HID_USAGE_PAGE          0x05u
#define HID_USAGE               0x09u
#define HID_COLLECTION          0xA1u
#define HID_END_COLLECTION      0xC0u
#define HID_LOGICAL_MIN         0x15u
#define HID_LOGICAL_MAX         0x25u /* or 0x26 with two bytes */
#define HID_REPORT_SIZE         0x75u
#define HID_REPORT_COUNT        0x95u
#define HID_INPUT               0x81u

#define HID_PAGE_DIGITIZER      0x0Du
#define HID_PAGE_DESKTOP        0x01u
#define HID_PAGE_CONSUMER       0x0Cu

#define DIGITIZER_TOUCH_SCREEN  0x04u
#define DIGITIZER_FINGER        0x22u
#define DIGITIZER_TIP_SWITCH    0x42u
#define DIGITIZER_TOUCH_VALID   0x47u
#define DIGITIZER_CONTACT_ID    0x51u
#define DIGITIZER_CONTACT_COUNT 0x54u
#define DESKTOP_X               0x30u
#define DESKTOP_Y               0x31u
#define DESKTOP_KEYBOARD        0x06u
#define CONSUMER_CONTROL        0x01u
#define CONSUMER_POWER          0x30u
#define CONSUMER_VOLUME_UP      0xE9u
#define CONSUMER_VOLUME_DOWN    0xEAu

#define INPUT_DATA_VAR_ABS      0x02u
#define INPUT_CONST_VAR_ABS     0x03u

/* Native macOS 27.3 ten-finger Touch Screen collection (matches UniXNU
 * NativeHidInput.cpp): Tip Switch (0x42), Touch Valid / Confidence (0x47),
 * Contact Identifier (0x51), normalized X/Y (0..32767), trailing Contact Count
 * (0x54). Without Touch Valid=1, IOHIDEventDriver treats contacts as palm. */
#define FINGER_COLLECTION                                                        \
    HID_USAGE, DIGITIZER_FINGER,                                                 \
    HID_COLLECTION, 0x02,                     /* Logical */                      \
      HID_USAGE, DIGITIZER_TIP_SWITCH,                                           \
      HID_LOGICAL_MIN, 0x00,                                                     \
      HID_LOGICAL_MAX, 0x01,                                                     \
      HID_REPORT_SIZE, 1,                                                        \
      HID_REPORT_COUNT, 1,                                                       \
      HID_INPUT, INPUT_DATA_VAR_ABS,                                             \
      HID_USAGE, DIGITIZER_TOUCH_VALID,                                          \
      HID_INPUT, INPUT_DATA_VAR_ABS,                                             \
      HID_REPORT_SIZE, 6,                                                        \
      HID_REPORT_COUNT, 1,                                                       \
      HID_INPUT, INPUT_CONST_VAR_ABS,                                            \
      HID_USAGE, DIGITIZER_CONTACT_ID,                                           \
      HID_REPORT_SIZE, 8,                                                        \
      HID_REPORT_COUNT, 1,                                                       \
      HID_LOGICAL_MIN, 0x00,                                                     \
      0x26, 0xFF, 0x00,                       /* Logical Maximum 255 */          \
      HID_INPUT, INPUT_DATA_VAR_ABS,                                             \
      HID_USAGE_PAGE, HID_PAGE_DESKTOP,                                          \
      HID_USAGE, DESKTOP_X,                                                      \
      HID_LOGICAL_MIN, 0x00,                                                     \
      0x26, 0xFF, 0x7F,                       /* Logical Maximum 32767 */        \
      HID_REPORT_SIZE, 16,                                                       \
      HID_REPORT_COUNT, 1,                                                       \
      HID_INPUT, INPUT_DATA_VAR_ABS,                                             \
      HID_USAGE, DESKTOP_Y,                                                      \
      HID_INPUT, INPUT_DATA_VAR_ABS,                                             \
      HID_USAGE_PAGE, HID_PAGE_DIGITIZER,                                        \
    HID_END_COLLECTION

const uint8_t tb710fu_hid_touch_descriptor[] = {
    HID_USAGE_PAGE, HID_PAGE_DIGITIZER,
    HID_USAGE, DIGITIZER_TOUCH_SCREEN,
    HID_COLLECTION, 0x01,                        /* Application */
    0x85, TB710FU_HID_TOUCH_REPORT_ID,           /* Report ID 3 */

    FINGER_COLLECTION, FINGER_COLLECTION, FINGER_COLLECTION, FINGER_COLLECTION,
    FINGER_COLLECTION, FINGER_COLLECTION, FINGER_COLLECTION, FINGER_COLLECTION,
    FINGER_COLLECTION, FINGER_COLLECTION,

    HID_USAGE, DIGITIZER_CONTACT_COUNT,
    HID_REPORT_SIZE, 8,
    HID_REPORT_COUNT, 1,
    HID_LOGICAL_MIN, 0x00,
    0x26, 0xFF, 0x00,                            /* Logical Maximum 255 */
    HID_INPUT, INPUT_DATA_VAR_ABS,
    HID_END_COLLECTION,
};
const uint8_t tb710fu_hid_keys_descriptor[] = {
    /* Primary usage must be Keyboard (1,6): on 26C5035r the only personality
     * declaring (0x0C,0x01) is "Peppy Touch Display" gated on Transport=FIFO.
     * "HID Keyboard Driver" matches (1,6) and handles Consumer-page media keys. */
    HID_USAGE_PAGE, HID_PAGE_DESKTOP,
    HID_USAGE, DESKTOP_KEYBOARD,
    HID_COLLECTION, 0x01,                        /* Application */
    HID_USAGE_PAGE, HID_PAGE_CONSUMER,
    HID_USAGE, CONSUMER_CONTROL,
    HID_COLLECTION, 0x02,                        /* Logical */
    HID_USAGE, CONSUMER_POWER,
    HID_USAGE, CONSUMER_VOLUME_UP,
    HID_USAGE, CONSUMER_VOLUME_DOWN,
    HID_LOGICAL_MIN, 0x00,
    HID_LOGICAL_MAX, 0x01,
    HID_REPORT_SIZE, 1,
    HID_REPORT_COUNT, 3,
    HID_INPUT, INPUT_DATA_VAR_ABS,
    HID_REPORT_SIZE, 5,
    HID_REPORT_COUNT, 1,
    HID_INPUT, INPUT_CONST_VAR_ABS,
    HID_END_COLLECTION,                          /* Logical, consumer */
    HID_END_COLLECTION,
};

const uint8_t tb710fu_hid_pointer_descriptor[] = {
    /* Absolute desktop pointer (Mouse 0x01/0x02): left button (1 bit) + 7 pad +
     * absolute X/Y (16-bit each, 0..32767) = 5 bytes, no Report ID. Matches
     * AppleUserHIDDrivers Mouse/Pointer personality on macOS 27.3. */
    HID_USAGE_PAGE, HID_PAGE_DESKTOP,
    HID_USAGE, 0x02u,                            /* Mouse */
    HID_COLLECTION, 0x01u,                       /* Application */
    HID_USAGE, 0x01u,                            /* Pointer */
    HID_COLLECTION, 0x00u,                       /* Physical */
    HID_USAGE_PAGE, 0x09u,                       /* Button */
    HID_USAGE, 0x01u,                            /* Button 1 (Left) */
    HID_LOGICAL_MIN, 0x00u,
    HID_LOGICAL_MAX, 0x01u,
    HID_REPORT_SIZE, 1u,
    HID_REPORT_COUNT, 1u,
    HID_INPUT, INPUT_DATA_VAR_ABS,
    HID_REPORT_SIZE, 7u,
    HID_REPORT_COUNT, 1u,
    HID_INPUT, INPUT_CONST_VAR_ABS,
    HID_USAGE_PAGE, HID_PAGE_DESKTOP,
    HID_USAGE, DESKTOP_X,
    HID_USAGE, DESKTOP_Y,
    HID_LOGICAL_MIN, 0x00u,
    0x26u, 0xFFu, 0x7Fu,                         /* Logical Maximum 32767 */
    HID_REPORT_SIZE, 16u,
    HID_REPORT_COUNT, 2u,
    HID_INPUT, INPUT_DATA_VAR_ABS,
    HID_END_COLLECTION,
    HID_END_COLLECTION,
};

const unsigned tb710fu_hid_touch_descriptor_bytes =
    (unsigned)(sizeof(tb710fu_hid_touch_descriptor) / sizeof(tb710fu_hid_touch_descriptor[0]));
const unsigned tb710fu_hid_keys_descriptor_bytes =
    (unsigned)(sizeof(tb710fu_hid_keys_descriptor) / sizeof(tb710fu_hid_keys_descriptor[0]));
const unsigned tb710fu_hid_pointer_descriptor_bytes =
    (unsigned)(sizeof(tb710fu_hid_pointer_descriptor) / sizeof(tb710fu_hid_pointer_descriptor[0]));

/* ---- bit writer ---- */

struct bit_writer {
    uint8_t *report;
    size_t bytes;
    unsigned bit;
    int overflow;
};

static void put_bits(struct bit_writer *writer, uint32_t value, unsigned bits)
{
    unsigned i;

    for (i = 0u; i < bits; ++i) {
        const unsigned index = writer->bit >> 3;
        const unsigned offset = writer->bit & 7u;

        if (index >= writer->bytes) {
            writer->overflow = 1;
            return;
        }
        if ((value >> i) & 1u) writer->report[index] |= (uint8_t)(1u << offset);
        writer->bit++;
    }
}

/* ---- report writers ---- */

unsigned tb710fu_hid_touch_report(const struct tb710fu_hid_contact *contacts, unsigned count,
                                  uint8_t *report, size_t bytes)
{
    struct bit_writer writer;
    unsigned i;

    if (!report || bytes < TB710FU_HID_TOUCH_BYTES) return 0;
    if (count > TB710FU_HID_TOUCH_MAX_CONTACTS) return 0;
    if (count != 0u && !contacts) return 0;
    memset(report, 0, bytes);
    report[0] = TB710FU_HID_TOUCH_REPORT_ID;
    writer.report = report + 1u;
    writer.bytes = bytes - 1u;
    writer.bit = 0u;
    writer.overflow = 0;

    for (i = 0u; i < TB710FU_HID_TOUCH_MAX_CONTACTS; ++i) {
        const struct tb710fu_hid_contact *contact = i < count ? &contacts[i] : NULL;
        uint16_t x, y;
        uint32_t flags;

        if (!contact || (contact->id == 0u && !contact->active)) {
            put_bits(&writer, 0u, 8u);
            put_bits(&writer, 0u, 8u);
            put_bits(&writer, 0u, 16u);
            put_bits(&writer, 0u, 16u);
            continue;
        }
        x = contact->x > TB710FU_HID_TOUCH_NORM_MAX ? TB710FU_HID_TOUCH_NORM_MAX : contact->x;
        y = contact->y > TB710FU_HID_TOUCH_NORM_MAX ? TB710FU_HID_TOUCH_NORM_MAX : contact->y;
        flags = contact->active ? 0x03u : 0x02u; /* bit0=TipSwitch, bit1=TouchValid */
        put_bits(&writer, flags, 2u);
        put_bits(&writer, 0u, 6u);
        put_bits(&writer, contact->id, 8u);
        put_bits(&writer, (uint32_t)x, 16u);
        put_bits(&writer, (uint32_t)y, 16u);
    }
    put_bits(&writer, count, 8u);
    if (writer.overflow || writer.bit != TB710FU_HID_TOUCH_PAYLOAD_BYTES * 8u) return 0;
    return TB710FU_HID_TOUCH_BYTES;
}

unsigned tb710fu_hid_key_report(unsigned keys, uint8_t *report, size_t bytes)
{
    if (!report || bytes < TB710FU_HID_KEY_BYTES) return 0;
    report[0] = (uint8_t)(keys & 0x7u);
    return TB710FU_HID_KEY_BYTES;
}

unsigned tb710fu_hid_pointer_report(int down, uint16_t x, uint16_t y,
                                    uint8_t *report, size_t bytes)
{
    if (!report || bytes < TB710FU_HID_POINTER_BYTES) return 0;
    if (x > TB710FU_HID_POINTER_MAX) x = TB710FU_HID_POINTER_MAX;
    if (y > TB710FU_HID_POINTER_MAX) y = TB710FU_HID_POINTER_MAX;
    report[0] = down ? 1u : 0u;
    report[1] = (uint8_t)(x & 0xFFu);
    report[2] = (uint8_t)(x >> 8);
    report[3] = (uint8_t)(y & 0xFFu);
    report[4] = (uint8_t)(y >> 8);
    return TB710FU_HID_POINTER_BYTES;
}

/* ---- descriptor interpreter (host tests and the probe's self-check) ---- */

struct hid_state {
    unsigned report_id;
    unsigned report_size;
    unsigned report_count;
    unsigned logical_max;
    int has_count;
    int has_size;
    int in_collection;
    unsigned bits;
};

unsigned tb710fu_hid_report_bits(const uint8_t *descriptor, size_t bytes, unsigned report_id)
{
    struct hid_state state;
    size_t offset = 0;

    if (!descriptor || bytes == 0u) return 0;
    memset(&state, 0, sizeof(state));
    state.report_id = 0u; /* descriptors without a report id report to id 0 */

    while (offset < bytes) {
        const uint8_t prefix = descriptor[offset];
        unsigned size;
        unsigned value = 0u;
        size_t payload;

        if (prefix == 0xFEu) {
            /* long item: skip its declared payload */
            const unsigned length = offset + 1u < bytes ? descriptor[offset + 1] : 0u;
            offset += 3u + length;
            continue;
        }
        size = prefix & 0x3u;
        if (size == 3u) size = 4u;
        payload = (size_t)size;
        if (offset + 1u + payload > bytes) return 0;
        switch (size) {
        case 1u: value = descriptor[offset + 1u]; break;
        case 2u: value = (unsigned)descriptor[offset + 1u] |
                         ((unsigned)descriptor[offset + 2u] << 8); break;
        case 4u: value = (unsigned)descriptor[offset + 1u] |
                         ((unsigned)descriptor[offset + 2u] << 8) |
                         ((unsigned)descriptor[offset + 3u] << 16) |
                         ((unsigned)descriptor[offset + 4u] << 24); break;
        default: value = 0u; break;
        }

        switch (prefix & 0xFCu) {
        case 0x84u: /* Report ID */
            state.report_id = value;
            break;
        case 0x74u: /* Report Size */
            state.report_size = value;
            state.has_size = 1;
            break;
        case 0x94u: /* Report Count */
            state.report_count = value;
            state.has_count = 1;
            break;
        case 0x24u: /* Logical Maximum */
            state.logical_max = value;
            break;
        case 0xA0u: /* Collection */
            state.in_collection = 1;
            break;
        case 0xC0u: /* End Collection */
            state.in_collection = 0;
            break;
        case 0x80u: /* Input */
            if (state.report_id == report_id) {
                if (!state.has_size || !state.has_count) return 0;
                state.bits += state.report_size * state.report_count;
            }
            break;
        default:
            break;
        }
        offset += 1u + payload;
    }
    return state.bits;
}
