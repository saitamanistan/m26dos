/* Clean-room VFAT Long File Name (LFN) & SFN implementation (SPEC-0005).
 * Zero heap allocation; pure data layer usable in both host tests and 16-bit kernel.
 */

#include "fs/vfat_lfn.h"

#include <string.h>

#include "dbcs/cp932.h"

static const uint8_t k_lfn_slot_offsets[VFAT_CHARS_PER_ENTRY] = {
    1, 3, 5, 7, 9,
    14, 16, 18, 20, 22, 24,
    28, 30
};

static uint16_t read_le16(const uint8_t *p) {
    return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8));
}

static void write_le16(uint8_t *p, uint16_t v) {
    p[0] = (uint8_t)(v & 0xFF);
    p[1] = (uint8_t)(v >> 8);
}

uint8_t vfat_sfn_checksum(const uint8_t sfn11[11]) {
    uint8_t sum = 0;
    int i;
    for (i = 0; i < 11; i++) {
        sum = (uint8_t)(((sum & 1) ? 0x80 : 0) + (sum >> 1) + sfn11[i]);
    }
    return sum;
}

int vfat_encode_lfn(const uint16_t *name, size_t name_len, uint8_t checksum,
                    uint8_t *out_entries, size_t out_cap_entries, size_t *out_count) {
    size_t count;
    size_t idx;

    if (name == NULL || out_entries == NULL || name_len == 0 || name_len > VFAT_MAX_LFN_CHARS) {
        return -1;
    }

    count = (name_len + (VFAT_CHARS_PER_ENTRY - 1)) / VFAT_CHARS_PER_ENTRY;
    if (out_cap_entries < count) {
        return -1;
    }

    for (idx = 0; idx < count; idx++) {
        size_t seq = count - idx; /* on-disk order: highest seq first, down to 1 */
        size_t base = (seq - 1) * VFAT_CHARS_PER_ENTRY;
        uint8_t *ent = out_entries + idx * 32;
        size_t k;

        memset(ent, 0, 32);
        ent[0] = (uint8_t)(seq | (idx == 0 ? VFAT_LAST_LONG_ENTRY : 0));
        ent[11] = VFAT_ATTR_LFN;
        ent[12] = 0x00;
        ent[13] = checksum;
        ent[26] = 0x00;
        ent[27] = 0x00;

        for (k = 0; k < VFAT_CHARS_PER_ENTRY; k++) {
            size_t pos = base + k;
            uint16_t val;
            if (pos < name_len) {
                val = name[pos];
            } else if (pos == name_len) {
                val = 0x0000;
            } else {
                val = 0xFFFF;
            }
            write_le16(ent + k_lfn_slot_offsets[k], val);
        }
    }

    if (out_count) {
        *out_count = count;
    }
    return 0;
}

int vfat_decode_lfn_sequence(const uint8_t *entries, size_t entry_count,
                             uint8_t expected_checksum,
                             uint16_t *out_name, size_t out_cap, size_t *out_len) {
    size_t idx;
    size_t o = 0;
    int terminated = 0;

    if (entries == NULL || out_name == NULL ||
        entry_count == 0 || entry_count > VFAT_MAX_LFN_ENTRIES) {
        return -1;
    }

    /* Validate headers and sequence ordering before decoding. */
    for (idx = 0; idx < entry_count; idx++) {
        const uint8_t *ent = entries + idx * 32;
        uint8_t seq = ent[0];
        size_t expected_seq = entry_count - idx;

        if (ent[11] != VFAT_ATTR_LFN) {
            return -1;
        }
        if (ent[13] != expected_checksum) {
            return -1;
        }
        if (idx == 0) {
            if ((seq & VFAT_LAST_LONG_ENTRY) == 0) {
                return -1;
            }
            if ((size_t)(seq & 0x3F) != entry_count) {
                return -1;
            }
        } else {
            if (seq != (uint8_t)expected_seq) {
                return -1;
            }
        }
    }

    /* Decode from lowest sequence (last on disk) to highest sequence (first on disk). */
    for (idx = entry_count; idx > 0; idx--) {
        const uint8_t *ent = entries + (idx - 1) * 32;
        size_t k;
        for (k = 0; k < VFAT_CHARS_PER_ENTRY; k++) {
            uint16_t ch = read_le16(ent + k_lfn_slot_offsets[k]);
            if (ch == 0x0000) {
                terminated = 1;
                break;
            }
            if (o >= out_cap) {
                return -1;
            }
            out_name[o++] = ch;
        }
        if (terminated) {
            break;
        }
    }

    if (out_len) {
        *out_len = o;
    }
    return 0;
}

static int is_sfn_illegal_ascii(uint8_t b) {
    switch (b) {
        case '"': case '*': case '+': case ',': case '.':
        case '/': case ':': case ';': case '<': case '=':
        case '>': case '?': case '[': case '\\': case ']':
        case '|':
            return 1;
        default:
            return 0;
    }
}

static size_t format_decimal(int v, char buf[12]) {
    char tmp[12];
    size_t n = 0;
    size_t i;
    if (v <= 0) {
        buf[0] = '0';
        return 1;
    }
    while (v > 0 && n < sizeof(tmp)) {
        tmp[n++] = (char)('0' + (v % 10));
        v /= 10;
    }
    for (i = 0; i < n; i++) {
        buf[i] = tmp[n - 1 - i];
    }
    return n;
}

/* Internal helper: generate SFN and report whether lossy conversion occurred. */
static int generate_sfn_ex(const char *lfn_cp932, uint8_t out_sfn11[11],
                           int numeric_tail, int *out_lossy) {
    const uint8_t *p = (const uint8_t *)lfn_cp932;
    size_t total_len;
    const char *dot;
    const uint8_t *base_start;
    size_t base_len;
    const uint8_t *ext_start;
    size_t ext_len;
    uint8_t base_buf[8];
    size_t base_out = 0;
    size_t max_base;
    char tail_buf[13];
    size_t tail_len = 0;
    size_t i;
    int lossy = 0;

    if (lfn_cp932 == NULL || out_sfn11 == NULL) {
        return -1;
    }

    total_len = strlen(lfn_cp932);
    if (total_len == 0) {
        return -1;
    }

    /* Trim leading spaces and dots. */
    while (total_len > 0 && (*p == ' ' || *p == '.')) {
        p++;
        total_len--;
        lossy = 1;
    }
    if (total_len == 0) {
        return -1;
    }

    memset(out_sfn11, ' ', 11);

    dot = cp932_last_dot((const char *)p);
    if (dot != NULL) {
        base_start = p;
        base_len = (size_t)(dot - (const char *)p);
        ext_start = (const uint8_t *)(dot + 1);
        ext_len = total_len - base_len - 1;
    } else {
        base_start = p;
        base_len = total_len;
        ext_start = NULL;
        ext_len = 0;
    }

    if (numeric_tail >= 1) {
        tail_buf[0] = '~';
        tail_len = 1 + format_decimal(numeric_tail, tail_buf + 1);
        if (tail_len > 7) {
            return -1;
        }
        max_base = 8 - tail_len;
    } else {
        max_base = 8;
    }

    i = 0;
    while (i < base_len) {
        size_t clen = cp932_char_len(base_start + i, base_len - i);
        if (clen == 1) {
            uint8_t ch = base_start[i];
            if (ch == ' ' || ch == '.') {
                lossy = 1;
                i++;
                continue;
            }
            if (is_sfn_illegal_ascii(ch)) {
                ch = '_';
                lossy = 1;
            } else {
                ch = cp932_ascii_upper(ch);
            }
            if (base_out < max_base) {
                base_buf[base_out++] = ch;
            } else {
                lossy = 1;
            }
        } else {
            if (base_out + 2 <= max_base) {
                base_buf[base_out++] = base_start[i];
                base_buf[base_out++] = base_start[i + 1];
            } else {
                lossy = 1;
                break; /* never split a 2-byte DBCS char */
            }
        }
        i += clen;
    }

    if (base_out == 0) {
        base_buf[base_out++] = '_';
        lossy = 1;
    }

    memcpy(out_sfn11, base_buf, base_out);
    if (numeric_tail >= 1) {
        memcpy(out_sfn11 + base_out, tail_buf, tail_len);
    }

    /* Extension (max 3 bytes, DBCS-safe). */
    i = 0;
    {
        size_t ext_out = 0;
        while (ext_start != NULL && i < ext_len) {
            size_t clen = cp932_char_len(ext_start + i, ext_len - i);
            if (clen == 1) {
                uint8_t ch = ext_start[i];
                if (ch == ' ') {
                    lossy = 1;
                    i++;
                    continue;
                }
                if (is_sfn_illegal_ascii(ch)) {
                    ch = '_';
                    lossy = 1;
                } else {
                    ch = cp932_ascii_upper(ch);
                }
                if (ext_out < 3) {
                    out_sfn11[8 + ext_out++] = ch;
                } else {
                    lossy = 1;
                }
            } else {
                if (ext_out + 2 <= 3) {
                    out_sfn11[8 + ext_out++] = ext_start[i];
                    out_sfn11[8 + ext_out++] = ext_start[i + 1];
                } else {
                    lossy = 1;
                    break;
                }
            }
            i += clen;
        }
    }

    if (out_lossy) {
        *out_lossy = lossy;
    }
    return 0;
}

int vfat_generate_sfn(const char *lfn_cp932, uint8_t out_sfn11[11], int numeric_tail) {
    return generate_sfn_ex(lfn_cp932, out_sfn11, numeric_tail, NULL);
}

int vfat_make_unique_sfn(const char *lfn_cp932,
                         int (*exists_fn)(const uint8_t sfn11[11], void *ctx),
                         void *ctx,
                         uint8_t out_sfn11[11]) {
    int lossy = 0;
    int tail;

    if (generate_sfn_ex(lfn_cp932, out_sfn11, 0, &lossy) != 0) {
        return -1;
    }
    if (!lossy && (exists_fn == NULL || !exists_fn(out_sfn11, ctx))) {
        return 0;
    }

    for (tail = 1; tail <= 9999; tail++) {
        if (generate_sfn_ex(lfn_cp932, out_sfn11, tail, NULL) != 0) {
            return -1;
        }
        if (exists_fn == NULL || !exists_fn(out_sfn11, ctx)) {
            return 0;
        }
    }
    return -1;
}
