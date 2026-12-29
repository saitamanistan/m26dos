/* Clean-room CP932 / Shift_JIS DBCS helpers (SPEC-0004).
 * Zero heap allocation; suitable for both host unit tests and 16-bit kernel.
 */

#include "dbcs/cp932.h"

#include <string.h>

static const uint8_t k_dbcs_table[6] = {
    0x81, 0x9F,
    0xE0, 0xFC,
    0x00, 0x00
};

typedef struct cp932_map_entry {
    uint16_t cp932;
    uint16_t u16;
} cp932_map_entry_t;

/* Phase 2 seed mapping table covering common test/UI kanji & kana (including 0x5C trail bytes).
 * Can be swapped for a full generated CP932 table in a later milestone without API changes.
 */
static const cp932_map_entry_t k_cp932_map[] = {
    /* Symbols / Hiragana / Katakana subset */
    { 0x8140, 0x3000 }, /* ideographic space */
    { 0x8141, 0x3001 }, /* 、 */
    { 0x8142, 0x3002 }, /* 。 */
    { 0x815B, 0x30FC }, /* ー */
    { 0x82A0, 0x3042 }, /* あ */
    { 0x82A2, 0x3044 }, /* い */
    { 0x82A4, 0x3046 }, /* う */
    { 0x82A6, 0x3048 }, /* え */
    { 0x82A8, 0x304A }, /* お */
    { 0x835C, 0x30BD }, /* ソ (trail 0x5C) */
    { 0x8365, 0x30C6 }, /* テ */
    { 0x8358, 0x30B9 }, /* ス */
    { 0x8367, 0x30C8 }, /* ト */
    /* Kanji including critical 0x5C trail-byte characters */
    { 0x8D5C, 0x69CB }, /* 構 (trail 0x5C) */
    { 0x8F5C, 0x5341 }, /* 十 (trail 0x5C) */
    { 0x905C, 0x7533 }, /* 申 (trail 0x5C) */
    { 0x93FA, 0x65E5 }, /* 日 */
    { 0x967B, 0x672C }, /* 本 */
    { 0x8CEA, 0x8A9E }, /* 語 */
    { 0x945C, 0x80FD }, /* 能 (trail 0x5C) */
    { 0x955C, 0x8868 }, /* 表 (trail 0x5C) */
};

static const size_t k_cp932_map_len = sizeof(k_cp932_map) / sizeof(k_cp932_map[0]);

int cp932_is_lead_byte(uint8_t b) {
    return (b >= 0x81 && b <= 0x9F) || (b >= 0xE0 && b <= 0xFC);
}

int cp932_is_trail_byte(uint8_t b) {
    return (b >= 0x40 && b <= 0x7E) || (b >= 0x80 && b <= 0xFC);
}

const uint8_t *cp932_dbcs_table(void) {
    return k_dbcs_table;
}

size_t cp932_char_len(const uint8_t *s, size_t max_len) {
    if (max_len == 0) {
        return 0;
    }
    if (max_len >= 2 && cp932_is_lead_byte(s[0]) && cp932_is_trail_byte(s[1])) {
        return 2;
    }
    return 1;
}

uint8_t cp932_ascii_upper(uint8_t b) {
    if (b >= 'a' && b <= 'z') {
        return (uint8_t)(b - ('a' - 'A'));
    }
    return b;
}

void cp932_strupr_inplace(uint8_t *s) {
    size_t i = 0;
    size_t n = strlen((const char *)s);
    while (i < n) {
        size_t len = cp932_char_len(s + i, n - i);
        if (len == 1) {
            s[i] = cp932_ascii_upper(s[i]);
        }
        i += len;
    }
}

int cp932_stricmp(const uint8_t *a, const uint8_t *b) {
    size_t ia = 0, ib = 0;
    size_t na = strlen((const char *)a);
    size_t nb = strlen((const char *)b);

    while (ia < na && ib < nb) {
        size_t la = cp932_char_len(a + ia, na - ia);
        size_t lb = cp932_char_len(b + ib, nb - ib);
        if (la == 1 && lb == 1) {
            uint8_t ca = cp932_ascii_upper(a[ia]);
            uint8_t cb = cp932_ascii_upper(b[ib]);
            if (ca != cb) {
                return (int)ca - (int)cb;
            }
        } else if (la == 2 && lb == 2) {
            if (a[ia] != b[ib]) {
                return (int)a[ia] - (int)b[ib];
            }
            if (a[ia + 1] != b[ib + 1]) {
                return (int)a[ia + 1] - (int)b[ib + 1];
            }
        } else {
            return (int)a[ia] - (int)b[ib];
        }
        ia += la;
        ib += lb;
    }
    if (ia == na && ib == nb) {
        return 0;
    }
    return (ia < na) ? 1 : -1;
}

const char *cp932_last_sep(const char *path) {
    const uint8_t *p = (const uint8_t *)path;
    size_t n = strlen(path);
    size_t i = 0;
    const char *last = NULL;

    while (i < n) {
        size_t len = cp932_char_len(p + i, n - i);
        if (len == 1 && (p[i] == '\\' || p[i] == '/')) {
            last = path + i;
        }
        i += len;
    }
    return last;
}

const char *cp932_last_dot(const char *name) {
    const uint8_t *p = (const uint8_t *)name;
    size_t n = strlen(name);
    size_t i = 0;
    const char *last = NULL;

    while (i < n) {
        size_t len = cp932_char_len(p + i, n - i);
        if (len == 1 && p[i] == '.') {
            last = name + i;
        }
        i += len;
    }
    return last;
}

static int lookup_cp932_to_u16(uint16_t pair, uint16_t *out) {
    size_t i;
    for (i = 0; i < k_cp932_map_len; i++) {
        if (k_cp932_map[i].cp932 == pair) {
            *out = k_cp932_map[i].u16;
            return 1;
        }
    }
    return 0;
}

static int lookup_u16_to_cp932(uint16_t u16, uint16_t *out) {
    size_t i;
    for (i = 0; i < k_cp932_map_len; i++) {
        if (k_cp932_map[i].u16 == u16) {
            *out = k_cp932_map[i].cp932;
            return 1;
        }
    }
    return 0;
}

int cp932_to_utf16(const uint8_t *src, size_t src_len,
                   uint16_t *dst, size_t dst_cap, size_t *out_len) {
    size_t i = 0;
    size_t o = 0;
    int replaced = 0;

    while (i < src_len) {
        size_t len = cp932_char_len(src + i, src_len - i);
        uint16_t ch;

        if (o >= dst_cap) {
            return -1;
        }
        if (len == 1) {
            uint8_t b = src[i];
            if (b < 0x80) {
                ch = b;
            } else if (b >= 0xA1 && b <= 0xDF) {
                ch = (uint16_t)(0xFF61 + (b - 0xA1));
            } else {
                ch = '?';
                replaced = 1;
            }
        } else {
            uint16_t pair = (uint16_t)(((uint16_t)src[i] << 8) | src[i + 1]);
            if (!lookup_cp932_to_u16(pair, &ch)) {
                ch = '?';
                replaced = 1;
            }
        }
        dst[o++] = ch;
        i += len;
    }

    if (out_len) {
        *out_len = o;
    }
    return replaced;
}

int utf16_to_cp932(const uint16_t *src, size_t src_len,
                   uint8_t *dst, size_t dst_cap, size_t *out_len) {
    size_t i;
    size_t o = 0;
    int replaced = 0;

    for (i = 0; i < src_len; i++) {
        uint16_t ch = src[i];
        uint16_t pair;

        if (ch < 0x80) {
            if (o >= dst_cap) {
                return -1;
            }
            dst[o++] = (uint8_t)ch;
        } else if (ch >= 0xFF61 && ch <= 0xFF9F) {
            if (o >= dst_cap) {
                return -1;
            }
            dst[o++] = (uint8_t)(0xA1 + (ch - 0xFF61));
        } else if (lookup_u16_to_cp932(ch, &pair)) {
            if (o + 1 >= dst_cap) {
                return -1;
            }
            dst[o++] = (uint8_t)(pair >> 8);
            dst[o++] = (uint8_t)(pair & 0xFF);
        } else {
            if (o >= dst_cap) {
                return -1;
            }
            dst[o++] = '?';
            replaced = 1;
        }
    }

    if (out_len) {
        *out_len = o;
    }
    return replaced;
}
