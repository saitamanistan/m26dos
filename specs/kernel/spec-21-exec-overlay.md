# SPEC-0050: `INT 21h AX=4B01h` (Load Only) / `AX=4B03h` (Load Overlay)

- Status: Implemented
- Unit: `kernel/int21-exec-overlay`
- Paired test: `tests/boot/run_exec_overlay_unicorn.py`

## 1. Identity

Contracts for `INT 21h AH=4Bh` subfunctions `AL=01h` (load without executing) and `AL=03h` (load overlay) under the MS-DOS 3.30 baseline.

## 2. Contracts

- **`AX=4B03h` (Load Overlay)**:
  - Inputs: `DS:DX` = ASCIIZ filename (supports drive prefix and subdirectory resolution), `ES:BX` = parameter block (`+0`: load segment, `+2`: relocation factor)
  - Behavior: Sequentially loads all clusters of the file into `load_seg:0000` and returns with `CF=0`.
  - If not found: `CF=1, AX=0002h`.
- **`AX=4B01h` (Load without executing)**:
  - Inputs: `DS:DX` = ASCIIZ filename, `ES:BX` = parameter block (`+02h/+04h`: cmdline far ptr, `+0Eh`: output `SP:SS`, `+12h`: output `IP:CS`)
  - Behavior: Initializes a PSP (`CD 20`, `memtop`, `parent_psp`, `cmdline`) at `child_psp = mcb_next_seg` (or `mcb_next_seg + 1` when allocating a 1-paragraph MCB header) and loads the file at `child_psp + 0x10`.
    - For `.COM`: Writes `[ES:BX + 0Eh] = FFFEh`, `[+10h] = child_psp`, `[+12h] = 0100h`, `[+14h] = child_psp` and returns `CF=0`.
    - For MZ/ZM `.EXE`: Per MS-DOS convention, strips the MZ header (`e_cparhdr` paragraphs) from memory and places the load module body at `image_seg = child_psp + 0x10`. Applies the relocation table (`e_crlc` entries) relative to `image_seg`, writes `[ES:BX + 0Eh] = e_sp`, `[+10h] = e_ss + image_seg`, `[+12h] = e_ip`, `[+14h] = e_cs + image_seg`, and returns `CF=0`.
    - Returns to the caller without executing, with `cur_psp = child_psp` (supports `Run` from built-in debuggers such as `TC.EXE`).
  - If not found: `CF=1, AX=0002h`.

## 3. `UNVERIFIED`

- Applying the MZ `.EXE` relocation table in `4B03h` is a target for future extension.
