# SPEC-0017: Keyboard Input (`INT 21h` + `A:\>` Line Editing, History & Completion)

- Status: Implemented (Phase 4.6)
- Unit: `dev/keyboard`
- Paired test: `tests/boot/run_keyboard_unicorn.py`

## 1. Identity

Contract for `m26dos` `INT 21h` keyboard input APIs (`01h`, `06h`, `07h`, `08h`, `0Ah`, `0Bh`, `0Ch`) and `A:\>` shell line editing (`BS`), command history (`↑`/`↓`), and `Tab` completion.

## 2. Contracts

| Feature | Input / Action | Expected Result |
|---|---|---|
| `AH=0Bh` | No key / key queued | Empty: `AL=00h`; Available: `AL=FFh` |
| `AH=06h DL=FFh` | No key / key queued | Empty: `ZF=1, AL=00h`; Available: `ZF=0, AL=char` |
| `AH=07h` / `08h` | Character key press | No echo, `AL=char` |
| `AH=01h` | Character key press | Echoed to TVRAM, `AL=char` |
| `AH=0Ah` | `"AB\x08C\r"` (max=10) | `actual=2`, `buf="AC\r"` |
| `AH=0Ch AL=07h` | Flush after queueing stale key | Old buffered key discarded (waits for next key) |
| Shell `BS` | `"EX\x08CHO kb-ok\r"` | `kb-ok` is printed to screen |
| Shell `↑` (`3Ah`) | `↑` + `\r` after running previous command | Previous command is re-executed |
| Shell `↓` (`3Dh`) | `↓` + `\r` after `↑` | Input line is cleared |

## 3. `UNVERIFIED`

- DBCS character-boundary cursor movement for `←`/`→`/`DEL`/`Home`/`End` will be extended when separating `COMMAND.COM` (`SPEC-0007`).
- Dispatching `INT 23h` on `Ctrl+C` / `Ctrl+Break` will be implemented in Phase 5.
