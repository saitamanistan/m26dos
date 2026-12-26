#ifndef M26DOS_FS_VFAT_LFN_H
#define M26DOS_FS_VFAT_LFN_H

#include <stddef.h>
#include <stdint.h>

/* SPEC-0005: VFAT Long File Name (LFN) directory entry & SFN helpers (clean-room). */

#define VFAT_ATTR_LFN          0x0F
#define VFAT_LAST_LONG_ENTRY   0x40
#define VFAT_CHARS_PER_ENTRY   13
#define VFAT_MAX_LFN_CHARS     255
#define VFAT_MAX_LFN_ENTRIES   20

uint8_t vfat_sfn_checksum(const uint8_t sfn11[11]);

int vfat_encode_lfn(const uint16_t *name, size_t name_len, uint8_t checksum,
                    uint8_t *out_entries, size_t out_cap_entries, size_t *out_count);

int vfat_decode_lfn_sequence(const uint8_t *entries, size_t entry_count,
                             uint8_t expected_checksum,
                             uint16_t *out_name, size_t out_cap, size_t *out_len);

int vfat_generate_sfn(const char *lfn_cp932, uint8_t out_sfn11[11], int numeric_tail);

int vfat_make_unique_sfn(const char *lfn_cp932,
                         int (*exists_fn)(const uint8_t sfn11[11], void *ctx),
                         void *ctx,
                         uint8_t out_sfn11[11]);

#endif /* M26DOS_FS_VFAT_LFN_H */
