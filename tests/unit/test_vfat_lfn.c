/* Unit tests for SPEC-0005 (VFAT / LFN encoding, decoding, checksum, SFN) */

#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "fs/vfat_lfn.h"

static uint8_t ref_checksum(const uint8_t sfn[11]) {
    uint8_t sum = 0;
    int i;
    for (i = 0; i < 11; i++) {
        sum = (uint8_t)(((sum & 1) ? 0x80 : 0) + (sum >> 1) + sfn[i]);
    }
    return sum;
}

static void assert_roundtrip_len(size_t n) {
    uint16_t src[VFAT_MAX_LFN_CHARS];
    uint16_t dst[VFAT_MAX_LFN_CHARS];
    uint8_t entries[VFAT_MAX_LFN_ENTRIES * 32];
    size_t i, count = 0, out_len = 0;
    const uint8_t sfn[11] = "TESTFI~1TXT";
    uint8_t csum = vfat_sfn_checksum(sfn);
    assert(csum == ref_checksum(sfn));

    for (i = 0; i < n; i++) {
        src[i] = (uint16_t)('A' + (i % 26));
    }

    assert(vfat_encode_lfn(src, n, csum, entries, VFAT_MAX_LFN_ENTRIES, &count) == 0);
    assert(count == (n + 12) / 13);
    assert(entries[0] == (uint8_t)(count | VFAT_LAST_LONG_ENTRY));
    assert(entries[11] == VFAT_ATTR_LFN);
    assert(entries[12] == 0x00);
    assert(entries[13] == csum);
    assert(entries[26] == 0x00 && entries[27] == 0x00);

    assert(vfat_decode_lfn_sequence(entries, count, csum, dst, VFAT_MAX_LFN_CHARS, &out_len) == 0);
    assert(out_len == n);
    assert(memcmp(src, dst, n * sizeof(uint16_t)) == 0);
}

static void test_lfn_boundaries(void) {
    uint16_t one[1] = { 'X' };
    uint8_t entries[VFAT_MAX_LFN_ENTRIES * 32];
    size_t count = 0;

    /* Invalid lengths */
    assert(vfat_encode_lfn(one, 0, 0, entries, VFAT_MAX_LFN_ENTRIES, &count) == -1);
    assert(vfat_encode_lfn(one, 256, 0, entries, VFAT_MAX_LFN_ENTRIES, &count) == -1);

    /* Key length boundaries */
    assert_roundtrip_len(1);
    assert_roundtrip_len(12);
    assert_roundtrip_len(13);
    assert_roundtrip_len(14);
    assert_roundtrip_len(26);
    assert_roundtrip_len(255);

    /* Exact 14-char check: first entry (seq 0x42) has 1 char, NUL, then 0xFFFF fill */
    {
        uint16_t s14[14];
        size_t i;
        for (i = 0; i < 14; i++) s14[i] = (uint16_t)('a' + i);
        assert(vfat_encode_lfn(s14, 14, 0x33, entries, VFAT_MAX_LFN_ENTRIES, &count) == 0);
        assert(count == 2);
        assert(entries[0] == 0x42);
        assert(entries[1] == 'n' && entries[2] == 0x00);   /* char 13 */
        assert(entries[3] == 0x00 && entries[4] == 0x00);  /* NUL terminator */
        assert(entries[5] == 0xFF && entries[6] == 0xFF);  /* padding */
        assert(entries[32] == 0x01);                       /* seq 1 */
    }
}

static void test_lfn_corruption_rejection(void) {
    uint16_t name[20];
    uint16_t out[32];
    uint8_t entries[4 * 32];
    size_t i, count = 0, out_len = 0;
    for (i = 0; i < 20; i++) name[i] = (uint16_t)('0' + (i % 10));

    assert(vfat_encode_lfn(name, 20, 0x5A, entries, 4, &count) == 0);
    assert(count == 2);

    /* Bad checksum */
    assert(vfat_decode_lfn_sequence(entries, count, 0x5B, out, 32, &out_len) == -1);

    /* Missing 0x40 last-entry flag */
    entries[0] &= ~VFAT_LAST_LONG_ENTRY;
    assert(vfat_decode_lfn_sequence(entries, count, 0x5A, out, 32, &out_len) == -1);
    entries[0] |= VFAT_LAST_LONG_ENTRY;

    /* Bad sequence order */
    entries[32] = 0x02;
    assert(vfat_decode_lfn_sequence(entries, count, 0x5A, out, 32, &out_len) == -1);
}

static void test_lfn_japanese_roundtrip(void) {
    /* "日本語表テスト.txt" */
    const uint16_t name[] = {
        0x65E5, 0x672C, 0x8A9E, 0x8868, 0x30C6, 0x30B9, 0x30C8,
        '.', 't', 'x', 't'
    };
    const size_t n = sizeof(name) / sizeof(name[0]);
    uint8_t entries[2 * 32];
    uint16_t out[32];
    size_t count = 0, out_len = 0;
    uint8_t csum = vfat_sfn_checksum((const uint8_t *)"JAPAN~1 TXT");

    assert(vfat_encode_lfn(name, n, csum, entries, 2, &count) == 0);
    assert(count == 1);
    assert(vfat_decode_lfn_sequence(entries, count, csum, out, 32, &out_len) == 0);
    assert(out_len == n);
    assert(memcmp(name, out, n * sizeof(uint16_t)) == 0);
}

static int collision_exists(const uint8_t sfn[11], void *ctx) {
    int *remaining = (int *)ctx;
    (void)sfn;
    if (*remaining > 0) {
        (*remaining)--;
        return 1;
    }
    return 0;
}

static void test_sfn_generation_and_collision(void) {
    uint8_t sfn[11];
    int rem;

    /* Simple 8.3 */
    assert(vfat_generate_sfn("hello.txt", sfn, 0) == 0);
    assert(memcmp(sfn, "HELLO   TXT", 11) == 0);

    /* Long name with numeric tail ~1 and ~10 */
    assert(vfat_generate_sfn("very long filename.txt", sfn, 1) == 0);
    assert(memcmp(sfn, "VERYLO~1TXT", 11) == 0);

    assert(vfat_generate_sfn("very long filename.txt", sfn, 10) == 0);
    assert(memcmp(sfn, "VERYL~10TXT", 11) == 0);

    /* DBCS boundary protection: 9 bytes of Japanese must not split 2-byte char at byte 8 */
    {
        const char jp[] = {
            (char)0x95, 0x5C, /* 表 (2B) */
            (char)0x83, 0x5C, /* ソ (2B) */
            (char)0x94, 0x5C, /* 能 (2B) */
            (char)0x8D, 0x5C, /* 構 (2B) */
            (char)0x8F, 0x5C, /* 十 (2B) */
            '.', 't', 'x', 't', '\0'
        };
        assert(vfat_generate_sfn(jp, sfn, 1) == 0);
        /* 3 DBCS chars (6B) + "~1" (2B) = 8B, extension "TXT" */
        assert(sfn[0] == 0x95 && sfn[1] == 0x5C);
        assert(sfn[2] == 0x83 && sfn[3] == 0x5C);
        assert(sfn[4] == 0x94 && sfn[5] == 0x5C);
        assert(sfn[6] == '~' && sfn[7] == '1');
        assert(memcmp(sfn + 8, "TXT", 3) == 0);
    }

    /* Unique collision avoidance through ~10 (name is lossy so plain form is skipped) */
    rem = 9; /* ~1..~9 collide => ~10 wins */
    assert(vfat_make_unique_sfn("very long filename.txt", collision_exists, &rem, sfn) == 0);
    assert(memcmp(sfn, "VERYL~10TXT", 11) == 0);
}

int main(void) {
    test_lfn_boundaries();
    test_lfn_corruption_rejection();
    test_lfn_japanese_roundtrip();
    test_sfn_generation_and_collision();
    printf("PASS: test_vfat_lfn (all assertions passed)\n");
    return 0;
}
