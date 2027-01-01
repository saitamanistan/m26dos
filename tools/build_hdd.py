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


def write_version_inc(build_dir: Path) -> str:
    try:
        tag = subprocess.check_output(
            ["git", "describe", "--tags", "--abbrev=0"],
            cwd=ROOT,
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        ver = tag[1:] if tag.startswith("v") else tag
    except Exception:
        ver = "0.1.3"
    (build_dir / "version.inc").write_text(f'%define M26DOS_VER "{ver}"\n', encoding="utf-8")
    return ver


def run_nasm(src: Path, dst: Path) -> None:
    if shutil.which("nasm"):
        cmd = ["nasm", "-f", "bin", "-DUSE_VERSION_INC", str(src), "-o", str(dst)]
    elif shutil.which("wsl"):
        src_rel = src.relative_to(ROOT).as_posix()
        dst_rel = dst.relative_to(ROOT).as_posix()
        cmd = ["wsl", "nasm", "-f", "bin", "-DUSE_VERSION_INC", src_rel, "-o", dst_rel]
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
        help="HDD size passed to pc98-disk mkhd (default: 20M so existing FAT16 512B/cluster tests stay green; pass --size 64M for larger images)",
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

    write_version_inc(build_dir)
    run_nasm(ROOT / "src" / "boot" / "hd_ipl.asm", hd_ipl_bin)
    run_nasm(ROOT / "src" / "kernel" / "entry.asm", kernel_bin)
    run_nasm(ROOT / "src" / "shell" / "command.asm", cmd_bin)
    util_bins = []
    for util in ("mem", "chkdsk", "sys", "format", "fdisk"):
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
    subprocess.run(
        [sys.executable, args.pc98_disk, "mkdir", str(out_hdi), "/BIN"],
        check=True,
    )
    for ub in util_bins:
        subprocess.run(
            [sys.executable, args.pc98_disk, "put", str(out_hdi), str(ub), "/BIN/" + ub.name],
            check=True,
        )
    extra_files: list[tuple[Path, str]] = []
    extra_dirs: list[str] = []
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
                    dname = "/" + p.name.upper()
                    if dname not in extra_dirs:
                        extra_dirs.append(dname)
                    for c in sorted(c for c in p.iterdir() if c.is_file()):
                        extra_files.append((c, f"{dname}/{c.name.upper()}"))
                elif p.is_file():
                    extra_files.append((p, "/" + p.name.upper()))
                else:
                    print(f"WARN: local HDD entry not found, skipping: {line}")
    for extra in args.add_file:
        ep = Path(extra)
        extra_files.append((ep, "/" + ep.name.upper()))

    for dname in extra_dirs:
        subprocess.run(
            [sys.executable, args.pc98_disk, "mkdir", str(out_hdi), dname],
            check=True,
        )

    for extra_path, dest_name in extra_files:
        subprocess.run(
            [sys.executable, args.pc98_disk, "put", str(out_hdi), str(extra_path), dest_name],
            check=True,
        )

    # Auto-generate AUTOEXEC.BAT with PATH including A:\BIN and extra subdirs (e.g. /VZ).
    existing_dests = {d.upper() for _, d in extra_files}
    if "/AUTOEXEC.BAT" not in existing_dests:
        path_entries = ["A:\\", "A:\\BIN"] + ["A:" + d.replace("/", "\\") for d in extra_dirs]
        autoexec = build_dir / "AUTOEXEC.BAT"
        autoexec.write_text(
            "@ECHO OFF\r\nPATH " + ";".join(path_entries) + "\r\n",
            encoding="ascii",
        )
        subprocess.run(
            [sys.executable, args.pc98_disk, "put", str(out_hdi), str(autoexec), "/AUTOEXEC.BAT"],
            check=True,
        )

    # Point MC98.INI EDITOR at A:\VZ\VZ.COM when /VZ/VZ.COM is present.
    if "/VZ/VZ.COM" in existing_dests and "/MC98.INI" not in existing_dests:
        mc98_ini = build_dir / "MC98.INI"
        mc98_ini.write_text("EDITOR=A:\\VZ\\VZ.COM\r\n", encoding="ascii")
        subprocess.run(
            [sys.executable, args.pc98_disk, "put", str(out_hdi), str(mc98_ini), "/MC98.INI"],
            check=True,
        )

    print(f"Built bootable m26dos HDD image: {out_hdi}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
