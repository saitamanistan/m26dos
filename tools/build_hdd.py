#!/usr/bin/env python3
"""Build a bootable PC-98 IDE .hdi HDD image for m26dos (SPEC-0030).

Uses:
  - nasm (native or via WSL fallback on Windows)
  - pc98-disk (path via PC98_DISK_DIR env var or ../pc98-disk)
"""

import argparse
import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DISK_TOOL = Path(
    os.environ.get("PC98_DISK_DIR", ROOT.parent / "pc98-disk")
) / "pc98-disk"


def run_nasm(src: Path, dst: Path) -> None:
    if shutil.which("nasm"):
        cmd = ["nasm", "-f", "bin", str(src), "-o", str(dst)]
    elif shutil.which("wsl"):
        src_rel = src.relative_to(ROOT).as_posix()
        dst_rel = dst.relative_to(ROOT).as_posix()
        cmd = ["wsl", "nasm", "-f", "bin", src_rel, "-o", dst_rel]
    else:
        raise RuntimeError("nasm not found (neither native nor via wsl)")
    subprocess.run(cmd, cwd=ROOT, check=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--out",
        default=str(ROOT / "build" / "m26dos-hdd.hdi"),
        help="output .hdi image path",
    )
    ap.add_argument(
        "--size",
        default="20M",
        help="HDD size passed to pc98-disk mkhd (default: 20M so FAT1 fits in 64KB)",
    )
    ap.add_argument(
        "--pc98-disk",
        default=str(DEFAULT_DISK_TOOL),
        help="path to pc98-disk CLI script (or set PC98_DISK_DIR)",
    )
    ap.add_argument(
        "--add-file",
        action="append",
        default=[],
        help="optional extra file to inject into the partition root directory (repeatable)",
    )
    ap.add_argument(
        "--local-files",
        default=str(ROOT / "build" / "local_hdd_files.txt"),
        help="optional gitignored text file listing extra local files/dirs to inject (default: build/local_hdd_files.txt)",
    )
    ap.add_argument(
        "--no-local-files",
        action="store_true",
        help="skip reading build/local_hdd_files.txt even if it exists",
    )
    args = ap.parse_args()

    out_hdi = Path(args.out)
    build_dir = ROOT / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    out_hdi.parent.mkdir(parents=True, exist_ok=True)

    hd_ipl_bin = build_dir / "hd_ipl.bin"
    kernel_bin = build_dir / "KERNEL.SYS"
    cmd_bin = build_dir / "COMMAND.COM"

    run_nasm(ROOT / "src" / "boot" / "hd_ipl.asm", hd_ipl_bin)
    run_nasm(ROOT / "src" / "kernel" / "entry.asm", kernel_bin)
    run_nasm(ROOT / "src" / "shell" / "command.asm", cmd_bin)
    util_bins = []
    for util in ("mem", "chkdsk", "sys", "format"):
        ub = build_dir / f"{util.upper()}.COM"
        run_nasm(ROOT / "src" / "utils" / f"{util}.asm", ub)
        util_bins.append(ub)

    subprocess.run(
        [
            sys.executable,
            args.pc98_disk,
            "mkhd",
            str(out_hdi),
            "--size",
            args.size,
            "--container",
            "hdi",
            "--fs",
            "fat16",
        ],
        check=True,
    )

    # Install 512-byte IPL into LBA 0 (right after HDI header), keeping LBA 1 partition table intact.
    hdi_data = bytearray(out_hdi.read_bytes())
    hdr_size = struct.unpack_from("<I", hdi_data, 8)[0]
    ipl = hd_ipl_bin.read_bytes()
    assert len(ipl) == 512, f"expected 512-byte hd_ipl.bin, got {len(ipl)}"
    assert ipl[4:8] == b"IPL1", "hd_ipl.bin missing IPL1 signature at +4..+7"
    hdi_data[hdr_size : hdr_size + 512] = ipl
    out_hdi.write_bytes(hdi_data)

    # Inject KERNEL.SYS, COMMAND.COM, and optional files
    subprocess.run(
        [sys.executable, args.pc98_disk, "put", str(out_hdi), str(kernel_bin), "/KERNEL.SYS"],
        check=True,
    )
    subprocess.run(
        [sys.executable, args.pc98_disk, "put", str(out_hdi), str(cmd_bin), "/COMMAND.COM"],
        check=True,
    )
    for ub in util_bins:
        subprocess.run(
            [sys.executable, args.pc98_disk, "put", str(out_hdi), str(ub), "/" + ub.name],
            check=True,
        )
    extra_files: list[Path] = []
    if not args.no_local_files:
        list_path = Path(args.local_files)
        if list_path.exists():
            for raw_line in list_path.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                p = Path(line)
                if not p.is_absolute():
                    p = ROOT / p
                if p.is_dir():
                    extra_files.extend(sorted(c for c in p.iterdir() if c.is_file()))
                elif p.is_file():
                    extra_files.append(p)
                else:
                    print(f"WARN: local HDD entry not found, skipping: {line}")
    extra_files.extend(Path(extra) for extra in args.add_file)

    for extra_path in extra_files:
        dest_name = "/" + extra_path.name.upper()
        subprocess.run(
            [sys.executable, args.pc98_disk, "put", str(out_hdi), str(extra_path), dest_name],
            check=True,
        )

    print(f"Built bootable m26dos HDD image: {out_hdi}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
