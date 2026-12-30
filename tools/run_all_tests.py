#!/usr/bin/env python3
"""Unified test runner for m26dos (host C unit tests + Unicorn boot/E2E tests).

Usage:
    python tools/run_all_tests.py [--bios-dir PATH] [--image PATH] [--fast]
"""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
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
DEFAULT_HDI = ROOT / "build" / "m26dos-hdd.hdi"

UNIT_TESTS = [
    "tests/unit/run_phase2_tests.py",
]

BOOT_TESTS = [
    "tests/boot/run_shell_smoke_unicorn.py",
    "tests/boot/run_shell_cmds_unicorn.py",
    "tests/boot/run_ctrl_r_unicorn.py",
    "tests/boot/run_hma_smoke_unicorn.py",
    "tests/boot/run_exec_lfn_unicorn.py",
    "tests/boot/run_file_tab_unicorn.py",
    "tests/boot/run_xms_smoke_unicorn.py",
    "tests/boot/run_ems_smoke_unicorn.py",
    "tests/boot/run_config_autoexec_unicorn.py",
    "tests/boot/run_config_device_unicorn.py",
    "tests/boot/run_disk_kbd_stress_unicorn.py",
    "tests/boot/run_exe_kanji_unicorn.py",
    "tests/boot/run_ansi_dsr_unicorn.py",
    "tests/boot/run_int21_batch_unicorn.py",
    "tests/boot/run_write_ops_unicorn.py",
    "tests/boot/run_write_trunc_unicorn.py",
    "tests/boot/run_lfn_api_unicorn.py",
    "tests/boot/run_dos33c_rest_unicorn.py",
    "tests/boot/run_jp_filename_unicorn.py",
    "tests/boot/run_keyboard_unicorn.py",
    "tests/boot/run_exec_contract_unicorn.py",
    "tests/boot/run_doschk_unicorn.py",
    "tests/boot/run_doschk2_unicorn.py",
    "tests/boot/run_doschk3_unicorn.py",
    "tests/boot/run_doschk4_unicorn.py",
    "tests/boot/run_doschk5_unicorn.py",
    "tests/boot/run_exec_api_unicorn.py",
    "tests/boot/run_exec_exe_unicorn.py",
    "tests/boot/run_tsr_unicorn.py",
    "tests/boot/run_indos_unicorn.py",
    "tests/boot/run_truename_unicorn.py",
    "tests/boot/run_file_datetime_unicorn.py",
    "tests/boot/run_dup_unicorn.py",
    "tests/boot/run_redir_stdout_unicorn.py",
    "tests/boot/run_nul_device_unicorn.py",
    "tests/boot/run_mcb_free_unicorn.py",
    "tests/boot/run_mz_mcb_unicorn.py",
    "tests/boot/run_mz_pklite_hdr_unicorn.py",
    "tests/boot/run_mz_overlay_load_unicorn.py",
    "tests/boot/run_stress_unicorn.py",
    "tests/boot/run_repeat_exec_unicorn.py",
    "tests/boot/run_sfn_space_unicorn.py",
    "tests/boot/run_find_nested_dta_unicorn.py",
    "tests/boot/run_4b01_mz_unicorn.py",
    "tests/boot/run_int33_stub_unicorn.py",
    "tests/boot/run_ioctl_unicorn.py",
    "tests/boot/run_sysvars_unicorn.py",
    "tests/boot/run_datetime_set_unicorn.py",
    "tests/boot/run_country_exterr_unicorn.py",
    "tests/boot/run_ext_country_unicorn.py",
    "tests/boot/run_set_handles_unicorn.py",
    "tests/boot/run_dpb_unicorn.py",
    "tests/boot/run_psp_unicorn.py",
    "tests/boot/run_psp_env_unicorn.py",
    "tests/boot/run_lock_unicorn.py",
    "tests/boot/run_net_stub_unicorn.py",
    "tests/boot/run_aux_unicorn.py",
    "tests/boot/run_exec_overlay_unicorn.py",
    "tests/boot/run_rename_subdir_unicorn.py",
    "tests/boot/run_fcb_unicorn.py",
    "tests/boot/run_fcb_find_unicorn.py",
    "tests/boot/run_drive_b_unicorn.py",
    "tests/boot/run_drive_path_unicorn.py",
    "tests/boot/run_tmpfile_unicorn.py",
    "tests/boot/run_subdir_unicorn.py",
    "tests/boot/run_mkdir_subdir_unicorn.py",
    "tests/boot/run_subdir_io_unicorn.py",
]

HDD_TESTS = [
    "tests/boot/run_hdd_boot_unicorn.py",
    "tests/boot/run_fat16_edge_unicorn.py",
    "tests/boot/run_cross_drive_tmpfile_unicorn.py",
    "tests/boot/run_cross_drive_exec_unicorn.py",
    "tests/boot/run_cross_drive_copy_unicorn.py",
    "tests/boot/run_fdd_boot_hdd_c_unicorn.py",
    "tests/boot/run_fn36_unicorn.py",
    "tests/boot/run_alloc_info_unicorn.py",
]

APP_TESTS = [
    "tests/boot/run_vz_smoke_unicorn.py",
    "tests/boot/run_vz_edit_unicorn.py",
    "tests/boot/run_mc98_smoke_unicorn.py",
]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--bios-dir", default=str(DEFAULT_BIOS_DIR))
    ap.add_argument("--image", default=str(DEFAULT_IMAGE))
    ap.add_argument("--hdi", default=str(DEFAULT_HDI))
    ap.add_argument("--fast", action="store_true", help="skip app E2E smoke tests")
    ap.add_argument("-j", "--jobs", type=int, default=4, help="parallel worker count")
    args = ap.parse_args()

    py = sys.executable
    suites = list(UNIT_TESTS) + list(BOOT_TESTS) + list(HDD_TESTS)
    if not args.fast:
        suites.extend(APP_TESTS)

    def run_one(idx: int, rel: str):
        script = ROOT / rel
        cmd = [py, str(script)]
        if rel in HDD_TESTS:
            cmd += ["--bios-dir", args.bios_dir, "--hdi", args.hdi]
        elif rel.startswith("tests/boot/"):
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
        return idx, status, rel, dt, last, out

    results = []
    t0_all = time.monotonic()
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as ex:
        futs = [ex.submit(run_one, i, rel) for i, rel in enumerate(suites)]
        for fut in as_completed(futs):
            results.append(fut.result())

    results.sort(key=lambda r: r[0])
    for _, status, rel, dt, last, out in results:
        print(f"[{status:4s}] {dt:5.1f}s  {rel}  -- {last}")
        if status == "FAIL":
            for line in out[-12:]:
                print(f"       | {line}")

    total_dt = time.monotonic() - t0_all
    passed = sum(1 for _, s, *_ in results if s == "PASS")
    skipped = sum(1 for _, s, *_ in results if s == "SKIP")
    failed = sum(1 for _, s, *_ in results if s == "FAIL")
    print(
        f"\nSummary: {passed} PASS, {skipped} SKIP, {failed} FAIL "
        f"({len(results)} total, {total_dt:.1f}s, jobs={max(1, args.jobs)})"
    )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
