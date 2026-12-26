/* Unit tests for SPEC-0004 (CP932 / DBCS text handling) */

#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "dbcs/cp932.h"

static void test_lead_byte_boundaries(void) {
    assert(cp932_is_lead_byte(0x80) == 0);
    assert(cp932_is_lead_byte(0x81) == 1);
    assert(cp932_is_lead_byte(0x9F) == 1);
    assert(cp932_is_lead_byte(0xA0) == 0);
    assert(cp932_is_lead_byte(0xDF) == 0);
    assert(cp932_is_lead_byte(0xE0) == 1);
    assert(cp932_is_lead_byte(0xFC) == 1);
    assert(cp932_is_lead_byte(0xFD) == 0);
}

static void test_dbcs_table(void) {
    const uint8_t *t = cp932_dbcs_table();
    assert(t[0] == 0x81 && t[1] == 0x9F);
    assert(t[2] == 0xE0 && t[3] == 0xFC);
    assert(t[4] == 0x00 && t[5] == 0x00);
}

static void test_char_len_and_dangling_lead(void) {
    const uint8_t hyou[] = { 0x95, 0x5C };       /* 表 */
    const uint8_t kana[] = { 0xB1 };             /* ｱ */
    const uint8_t bad_trail[] = { 0x81, 0x7F };  /* 0x7F is invalid trail */
    const uint8_t dangling[] = { 0x81 };

    assert(cp932_char_len(hyou, 0) == 0);
    assert(cp932_char_len(hyou, 2) == 2);
    assert(cp932_char_len(hyou, 1) == 1);
    assert(cp932_char_len(kana, 1) == 1);
    assert(cp932_char_len(bad_trail, 2) == 1);
    assert(cp932_char_len(dangling, 1) == 1);
}

static void test_0x5c_trail_byte_path_sep(void) {
    /* "A:\\表\\ソ能.txt" in CP932 */
    const char path1[] = {
        'A', ':', '\\',
        (char)0x95, 0x5C, '\\',            /* 表\ */
        (char)0x83, 0x5C, (char)0x94, 0x5C, '.', 't', 'x', 't', '\0' /* ソ能.txt */
    };
    const char *sep = cp932_last_sep(path1);
    assert(sep == path1 + 5);

    /* Filename only containing 0x5C trail bytes: no separator at all! */
    const char name_only[] = {
        (char)0x95, 0x5C, /* 表 */
        (char)0x83, 0x5C, /* ソ */
        (char)0x94, 0x5C, /* 能 */
        (char)0x8D, 0x5C, /* 構 */
        (char)0x8F, 0x5C, /* 十 */
        (char)0x90, 0x5C, /* 申 */
        '\0'
    };
    assert(cp932_last_sep(name_only) == NULL);

    const char with_dot[] = { (char)0x95, 0x5C, '.', 't', 'x', 't', '\0' };
    assert(cp932_last_dot(with_dot) == with_dot + 2);
}

static void test_strupr_and_stricmp_dbcs_safe(void) {
    /* 0x81 0x61 is a DBCS pair whose trail byte equals ASCII 'a' (0x61). */
    uint8_t s[] = { 0x81, 0x61, 'a', 'b', 'Z', 0x00 };
    cp932_strupr_inplace(s);
    assert(s[0] == 0x81 && s[1] == 0x61);
    assert(s[2] == 'A' && s[3] == 'B' && s[4] == 'Z');

    const uint8_t a[] = { 0x95, 0x5C, 't', 'E', 's', 't', 0x00 };
    const uint8_t b[] = { 0x95, 0x5C, 'T', 'e', 'S', 'T', 0x00 };
    assert(cp932_stricmp(a, b) == 0);
}

static void test_utf16_cp932_roundtrip(void) {
    /* ASCII + half-width kana + kanji (表 ソ 能 構) */
    const uint8_t src[] = {
        'f', 'i', 'l', 'e', '_',
        0xB1, 0xB2,                         /* ｱｲ */
        0x95, 0x5C,                         /* 表 U+8868 */
        0x83, 0x5C,                         /* ソ U+30BD */
        0x94, 0x5C,                         /* 能 U+80FD */
        0x8D, 0x5C                          /* 構 U+69CB */
    };
    uint16_t u16[32];
    size_t u16_len = 0;
    int rc = cp932_to_utf16(src, sizeof(src), u16, 32, &u16_len);
    assert(rc == 0);
    assert(u16_len == 11);
    assert(u16[5] == 0xFF71); /* ｱ */
    assert(u16[6] == 0xFF72); /* ｲ */
    assert(u16[7] == 0x8868); /* 表 */
    assert(u16[8] == 0x30BD); /* ソ */
    assert(u16[9] == 0x80FD); /* 能 */
    assert(u16[10] == 0x69CB);/* 構 */

    uint8_t back[32];
    size_t back_len = 0;
    rc = utf16_to_cp932(u16, u16_len, back, sizeof(back), &back_len);
    assert(rc == 0);
    assert(back_len == sizeof(src));
    assert(memcmp(back, src, sizeof(src)) == 0);

    /* Unmapped character falls back to '?' with rc == 1 */
    const uint16_t unmapped[] = { 0x0416 }; /* Cyrillic Zhe */
    rc = utf16_to_cp932(unmapped, 1, back, sizeof(back), &back_len);
    assert(rc == 1 && back_len == 1 && back[0] == '?');
}

int main(void) {
    test_lead_byte_boundaries();
    test_dbcs_table();
    test_char_len_and_dangling_lead();
    test_0x5c_trail_byte_path_sep();
    test_strupr_and_stricmp_dbcs_safe();
    test_utf16_cp932_roundtrip();
    printf("PASS: test_cp932 (all assertions passed)\n");
    return 0;
}
