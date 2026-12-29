# Reference Repositories & Related Projects

This is the list of repositories referenced or used for investigation, specification, building, and verification of `m26dos`.
References to external implementations follow [docs/clean-room-policy.md](./clean-room-policy.md), maintaining a clean-room boundary through `specs/`.

## Related Projects (GitHub)

| Project | Repository URL | Role |
|---|---|---|
| `pc98-clean-bios` | https://github.com/saitamanistan/pc98-clean-bios | Execution target BIOS (clean-room PC-98 BIOS). References/uses `spec/`, `unicorn-harness/`, `tests/run_tests.py`, etc. |
| `pc98-disk` | https://github.com/saitamanistan/pc98-disk | Disk image creation and manipulation tool (`.img` / `.fdi` / `.hdi` / `.nhd` / `.d88`, `FAT12`/`FAT16`, `mkfd`/`mkhd`/`sys`/`build` TOML recipes). |
| `mc98` | https://github.com/saitamanistan/mc98 | Dual-pane file manager for PC-98 (built with Open Watcom). Also usable as a real-application test target and for VZ integration. |
| `fdkernel` (FreeDOS(98)) | https://github.com/lpproj/fdkernel | FreeDOS(98) kernel (`nec98test_cherry-picked` branch, etc.). Strictly for research and specification extraction. |
| `FDOS/kernel` (FreeDOS) | https://github.com/FDOS/kernel | FreeDOS kernel. Strictly for research and specification extraction. |
| `dosbox-x` | https://github.com/joncampbell123/dosbox-x | DOSBox-X (PC-98 mode, DOS/LFN edge-case verification, cross-check candidate. Releases: https://github.com/joncampbell123/dosbox-x/releases). |

## Upstream & External References

- **NEC PC-9800 MS-DOS 3.3C Reference Manual (Vol. 1)**: https://archive.org/details/PC9800MSDOS3.3CS3.3CVol.1 (for verifying PC-98-specific MS-DOS 3.3C specifications)

## Operational Notes

- Specify local checkout paths for each repository via environment variables (e.g., `PC98_CLEAN_BIOS_DIR`) and never commit local absolute paths.
- `pc98-clean-bios` is built using Open Watcom V2.
- The VZ editor binary (`VZ.COM`, etc.) is a commercial/external distribution and must not be included in this repository; integrate it only in the local verification environment (e.g., disk image build recipes).
