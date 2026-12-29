#ifndef M26DOS_DBCS_CP932_H
#define M26DOS_DBCS_CP932_H

#include <stddef.h>
#include <stdint.h>

/* SPEC-0004: CP932 / Shift_JIS DBCS text handling (clean-room, zero-alloc). */

int cp932_is_lead_byte(uint8_t b);
int cp932_is_trail_byte(uint8_t b);
const uint8_t *cp932_dbcs_table(void);

size_t cp932_char_len(const uint8_t *s, size_t max_len);
uint8_t cp932_ascii_upper(uint8_t b);
void cp932_strupr_inplace(uint8_t *s);
int cp932_stricmp(const uint8_t *a, const uint8_t *b);

const char *cp932_last_sep(const char *path);
const char *cp932_last_dot(const char *name);

/* Returns 0 on exact conversion, 1 if replacement '?' occurred, -1 on buffer too small. */
int cp932_to_utf16(const uint8_t *src, size_t src_len,
                   uint16_t *dst, size_t dst_cap, size_t *out_len);
int utf16_to_cp932(const uint16_t *src, size_t src_len,
                   uint8_t *dst, size_t dst_cap, size_t *out_len);

#endif /* M26DOS_DBCS_CP932_H */
