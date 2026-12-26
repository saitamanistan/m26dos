#!/usr/bin/env python3
"""Unified test runner for m26dos (host C unit tests + Unicorn boot/E2E tests).

Usage:
    python tools/run_all_tests.py [--bios-dir PATH] [--image PATH] [--fast]
"""

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BIOS_DIR = Path(
    os.environ.get("PC98_CLEAN_BIOS_DIR", ROOT.parent / "pc98-clean-bios")
)
DEFAULT_IMAGE = ROOT / "build" / "m26dos-boot.img"

UNIT_TESTS = [
    "tests/unit/run_phase2_tests.py",
]

BOOT_TESTS = [
    "tests/boot/run_shell_smoke_unicorn.py",
    "tests/boot/run_hma_smoke_unicorn.py",
    "tests/boot/run_exec_lfn_unicorn.py",
    "tests/boot/run_file_tab_unicorn.py",
    "tests/boot/run_xms_smoke_unicorn.py",
    "tests/boot/run_ems_smoke_unicorn.py",
    "tests/boot/run_config_autoexec_unicorn.py",
    "tests/boot/run_exe_kanji_unicorn.py",
    "tests/boot/run_int21_batch_unicorn.py",
    "tests/boot/run_write_ops_unicorn.py",
    "tests/boot/run_lfn_api_unicorn.py",
    "tests/boot/run_dos33c_rest_unicorn.py",
    "tests/boot/run_jp_filename_unicorn.py",
    "tests/boot/run_keyboard_unicorn.py",
    "tests/boot/run_exec_contract_unicorn.py",
]

APP_TESTS = [
    "tests/boot/run_vz_smoke_unicorn.py",
]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--bios-dir", default=str(DEFAULT_BIOS_DIR))
    ap.add_argument("--image", default=str(DEFAULT_IMAGE))
    ap.add_argument("--fast", action="store_true", help="skip app E2E smoke tests")
    args = ap.parse_args()

    py = sys.executable
    suites = list(UNIT_TESTS) + list(BOOT_TESTS)
    if not args.fast:
        suites.extend(APP_TESTS)

    results = []
    t0_all = time.monotonic()
    for rel in suites:
        script = ROOT / rel
        cmd = [py, str(script)]
        if rel.startswith("tests/boot/"):
            cmd += ["--bios-dir", args.bios_dir, "--image", args.image]
        t0 = time.monotonic()
        proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True)
        dt = time.monotonic() - t0
        ok = proc.returncode == 0
        out = (proc.stdout + proc.stderr).strip().splitlines()
        last = out[-1] if out else ""
        if ok and last.startswith("SKIP:"):
            status = "SKIP"
        elif ok:
            status = "PASS"
        else:
            status = "FAIL"
        results.append((status, rel, dt, last))
        print(f"[{status:4s}] {dt:5.1f}s  {rel}  -- {last}")
        if not ok:
            for line in out[-12:]:
                print(f"       | {line}")

    total_dt = time.monotonic() - t0_all
    passed = sum(1 for s, *_ in results if s == "PASS")
    skipped = sum(1 for s, *_ in results if s == "SKIP")
    failed = sum(1 for s, *_ in results if s == "FAIL")
    print(
        f"\nSummary: {passed} PASS, {skipped} SKIP, {failed} FAIL "
        f"({len(results)} total, {total_dt:.1f}s)"
    )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
