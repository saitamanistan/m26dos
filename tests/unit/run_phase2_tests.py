#!/usr/bin/env python3
"""Compile and run Phase 2 clean-room C unit tests (SPEC-0004, SPEC-0005)."""

import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "build" / "tests"


def run_gcc(sources, out_bin):
    out_bin.parent.mkdir(parents=True, exist_ok=True)
    if shutil.which("gcc"):
        cmd = ["gcc", "-std=c99", "-Wall", "-Wextra", "-Werror", "-I", str(ROOT / "src")]
        cmd += [str(s) for s in sources]
        cmd += ["-o", str(out_bin)]
        run_cmd = [str(out_bin)]
    elif shutil.which("wsl"):
        rel_srcs = [s.relative_to(ROOT).as_posix() for s in sources]
        rel_out = out_bin.relative_to(ROOT).as_posix()
        cmd = ["wsl", "gcc", "-std=c99", "-Wall", "-Wextra", "-Werror", "-I", "src"]
        cmd += rel_srcs
        cmd += ["-o", rel_out]
        run_cmd = ["wsl", f"./{rel_out}"]
    else:
        raise RuntimeError("gcc not found (neither native nor via wsl)")

    subprocess.run(cmd, cwd=ROOT, check=True)
    subprocess.run(run_cmd, cwd=ROOT, check=True)


def main():
    run_gcc(
        [ROOT / "src" / "dbcs" / "cp932.c", ROOT / "tests" / "unit" / "test_cp932.c"],
        BUILD / "test_cp932",
    )
    run_gcc(
        [
            ROOT / "src" / "dbcs" / "cp932.c",
            ROOT / "src" / "fs" / "vfat_lfn.c",
            ROOT / "tests" / "unit" / "test_vfat_lfn.c",
        ],
        BUILD / "test_vfat_lfn",
    )
    print("ALL PHASE 2 UNIT TESTS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
