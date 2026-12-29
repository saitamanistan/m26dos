# SPEC-0051: Default `INT 33h` Stub When No Mouse Driver Is Installed

- Status: Implemented
- Unit: `kernel/int33-mouse-stub`
- Paired test: `tests/boot/run_int33_stub_unicorn.py`

## 1. Identity

Initialization contract for `IVT 33h` (`0000:00CCh`).

## 2. Contracts

- At kernel initialization, set `IVT 33h` to a valid `iret` stub (not `0000:0000`).
- Even if an application (e.g., `MPS.EXE` / Multi Paint System) calls `INT 33h` (`AX=0000h`: mouse reset) without checking `IVT 33h` when no mouse driver is installed, it does not run off to `0000:0000` and safely returns with `AX=0000h` (mouse not detected).
- Does not prevent an external mouse driver (`MOUSE.COM`, etc.) from later replacing `IVT 33h` via `INT 21h AH=25h`.

## 3. `UNVERIFIED`

- Full `INT 33h` functionality for real PC-98 bus mouse hardware (coordinates, buttons, cursor rendering, etc.) is not implemented.
