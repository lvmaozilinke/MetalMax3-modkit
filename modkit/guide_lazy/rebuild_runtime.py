"""Developer check for the portable runtime (requires keystone-engine).

Run from toolbox root: python -m modkit.guide_lazy.rebuild_runtime old-guide.nds
The input must contain the supported old resident. The command only checks the
distributed runtime; it does not overwrite any ROM or asset.
"""
import argparse
from pathlib import Path

from . import install
from .guide_code import build_allocator
from .guide_lazy_resource import make_split
from .guide_lazy_runtime import assemble
from .guide_payload import build_payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("legacy", type=Path)
    args = parser.parse_args()
    nds, _ = install.compat._vendor_modules()
    rom = nds.NintendoDSRom(args.legacy.read_bytes())
    main, _, _, resident = rom.loadArm9().sections
    if (resident.ramAddress != install.M or install.sha(resident.data) != install.LEGACY_SHA):
        parser.error("input does not contain the supported old guide resident")
    split = make_split(build_payload(bytearray(resident.data)))
    clone_at, allocator = build_allocator(main)
    entry = clone_at + len(allocator)
    for fid in (install.BASE_FID, install.BASE_FID + 1, 0x1357, 0xFFFF - len(split.pages)):
        actual, symbols = assemble(entry, clone_at, fid, split)
        info, distributed = install.runtime(fid)
        assert symbols == info["symbols"] and actual == distributed, fid
    print("Portable runtime matches the maintained assembly (four NitroFS offsets).")


if __name__ == "__main__":
    main()
