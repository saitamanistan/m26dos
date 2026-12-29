# SPEC-0011: MZ `.EXE` Loader (Minimal)

- Status: Implemented (Phase 4 — Green on `pc98-clean-bios` Unicorn harness)
- Unit: `kernel/exe-loader`
- Paired test: `tests/boot/run_exe_kanji_unicorn.py`

## 1. Identity

Specification for searching, loading, relocating, and executing external `.EXE` files (MZ format, e.g., `MC98.EXE`) from the `A:\>` prompt and returning to the prompt on `INT 20h` / `INT 21h AH=4Ch`.

## 2. MZ Header Contract

| Offset | Size | Contents |
|---|---|---|
| `00h` | 2 | Signature `'MZ'` (`4D 5A`) or `'ZM'` (`5A 4D`) |
| `06h` | 2 | Relocation entry count (`e_crlc`) |
| `08h` | 2 | Header size (in 16-byte paragraphs, `e_cparhdr`) |
| `0Eh` | 2 | Initial `SS` (relative to load segment) |
| `10h` | 2 | Initial `SP` |
| `14h` | 2 | Initial `IP` |
| `16h` | 2 | Initial `CS` (relative to load segment) |
| `18h` | 2 | Relocation table start offset (`e_lfarlc`) |

## 3. Load and Execution Procedure

1. When executing a command, if `<NAME>.COM` is not found, search the root directory for `<NAME>.EXE` (if the `.EXE` extension is explicitly specified, search directly for `.EXE`).
2. Rather than loading the whole file into `EXE_RAW_SEG` (a temporary region), **read the header (first cluster) into `TMP_SEG`** and place the image body (`e_cparhdr * 16` onward) contiguously at `load_seg = PSP_SEG + 0x10` (`0070:0000`).
   - To keep it simple and support `.EXE` files > 64KB, first load all clusters at `load_seg`, perform relocations, and then **compact-copy only the image body forward to `0070:0000`** (or add the header-size paragraphs to the `load_seg` base and execute directly! → **Very clean!**)
   - Wait: If `image_seg = PSP_SEG + 0x10 + e_cparhdr`, then **simply loading the file directly into `PSP_SEG + 0x10` in a single pass** places the image at `image_seg` with zero copying!
3. Read each relocation entry `(off, seg)` and perform `word [(image_seg + seg) : off] += image_seg`.
4. Build a minimal PSP at `PSP_SEG` (`0060:0000`) (`CD 20`, `kern_ss`, command-line tail).
5. Set `DS = ES = PSP_SEG`, `SS = image_seg + e_ss`, `SP = e_sp`, and launch via `far jump (image_seg + e_cs):e_ip`.
6. After termination (`INT 20h` / `INT 21h AH=4Ch`), save `last_rc`, restore kernel `DS=ES=CS` and `SS:SP`, and return to `A:\>`.

## 4. `UNVERIFIED`

- Exact MCB block boundary setup using `e_minalloc` / `e_maxalloc` will be refined in a follow-up step.
- `.EXE` lookup in subdirectories and `PATH` lookup will be implemented in the next Phase 4 stage.
