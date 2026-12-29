# Memory Map & HIGH Memory Layout Specification (`specs/memory-map.md`)

To leave the maximum amount of conventional memory (640 KiB) free for applications (`COMMAND.COM` / VZ editor / `MC98`), `m26dos` relocates the kernel body into the **HIGH memory area** immediately after boot.

## 1. Physical Memory Map (as of Phase 3.5)

| Physical Address | Segment:Offset | Purpose |
|---|---|---|
| `00000h..003FFh` | `0000:0000..03FF` | Interrupt Vector Table (IVT) |
| `00400h..005FFh` | `0000:0400..05FF` | PC-98 BIOS work area (`0584h` boot device, etc.) |
| `00600h..0060Fh` | `0060:0000` | Initial kernel entry from IPL (free after relocation / candidate start for future MCB) |
| `00610h..8FFFFh` | `0061:0000..8FFF:000F` | **Free conventional memory area** (for applications, `COMMAND.COM`, VZ) |
| `90000h..97FFFh` | `9000:0000..97FF:000F` | **TOP fallback area** (kernel target when extended memory / HMA is unavailable, 32 KiB) |
| `98000h..9A3FFh` | `9800:0000..9A3F:000F` | FAT1 / Root Dir / TMP buffers (`FAT_SEG=9800h`, `ROOT_SEG=9880h`, `TMP_SEG=9A00h`) |
| `9F000h..9FFFFh` | `9F00:0000..9FFF:000F` | Kernel stack (`SS=9F00h, SP=0FFEh`) |
| `A0000h..A3FFFh` | `A000:0000..A3FF:000F` | PC-98 Text VRAM (characters / attributes) |
| `100000h..10FFEFh` | `FFFF:0010..FFFF:FFFF` | **HMA (High Memory Area, ~64 KiB)** — kernel resident location when extended memory is enabled |

## 2. A20 Gate Control (PC-98)

- Reference evidence: `pc98-clean-bios` `unicorn-harness/bios/bios_harness.py` (PC-98 ports `0F2h` / `0F6h` model)
  - `OUT 0F2h, AL`: Enable A20 gate
  - `OUT 0F6h, 02h`: Enable A20 gate
  - `OUT 0F6h, 03h`: Mask A20 gate

## 3. Relocation Algorithm (`src/kernel/entry.asm`)

1. Receive control from IPL at `0060:0000` (`AL = boot_dev`).
2. Enable the A20 gate (`out 0xF2, al` / `mov al, 0x02; out 0xF6, al`).
3. **HMA Probe** (saving and restoring original bytes to avoid corruption):
   - First verify that PC-98 BIOS work area `0000:0401h` (`EXPMMSZ`, extended memory above 1 MiB in 128 KiB units) is non-zero (if `0`, immediately fall back to `TOP` without touching `100000h`).
   - Save values at `0000:0000` and `FFFF:0010`, write inverted bytes (2 patterns) to `FFFF:0010`, verify that `0000:0000` does not change and `FFFF:0010` reads back the written values, then restore both.
4. Determine target relocation segment `dest_seg`:
   - HMA available: `dest_seg = 0xFFFF` (execution address `FFFF:0010`, physical `100000h`)
   - HMA unavailable (640 KiB only): `dest_seg = 0x9000` (execution address `9000:0010`, physical `90010h`; reserves 32 KiB below `FAT_SEG=9800h` and caps `mcb_limit_seg = 0x9000`)
5. Copy the kernel body (file offsets `0x0010..kernel_end`) from `0060:0010` → `dest_seg:0010` using `rep movsb`.
   - Because `0x0000..0x000F` contains a jump to the relocator plus a minimal stub, **all offsets match identically under both `0xFFFF:0010` and `0x9000:0010`**.
6. Far jump (`retf`) to `dest_seg:kernel_body` and register `INT 20h` / `INT 21h` / `INT 29h` in the IVT using the relocated `CS`.
7. Display the location and free conventional memory in the boot banner:
   - On HMA: `Kernel: HMA (FFFF:0010) | Free conv: 634 KB`
   - On TOP: `Kernel: TOP (9000:0010) | Free conv: 574 KB`

## 4. Test Contract

- `tests/boot/run_hma_smoke_unicorn.py`:
  - With `ext_mib=1`: screen displays `Kernel: HMA (FFFF:0010)`, IVT `INT 21h` segment is `0xFFFF`, and `VER` / `DIR` / `ECHO` pass.
  - With `ext_mib=0`: screen displays `Kernel: TOP (9000:0010)`, IVT `INT 21h` segment is `0x9000`, and `VER` / `DIR` / `ECHO` pass.

## 5. `UNVERIFIED`

- A20 enable timing (whether a wait is needed after `OUT 0F2h`) on real PC-98 286/386 hardware is unverified on physical machines (to be tuned during Phase 5 / hardware verification).
- Although this specification handles preventing false HMA detection on `ext_mib=0` machines with floating bus values (writing and reading back multiple byte patterns), hardware-specific cache/mirroring behavior on real machines is unverified.
- When `HIMEM.SYS` / `EMM386` are introduced later, kernel A20 control and the XMS driver's HMA reservation contract (`INT 2Fh AX=4310h`) will need to be coordinated.
