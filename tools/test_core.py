# -*- coding: utf-8 -*-
"""Regression tests for ROM helpers and packaging checks.

Run with:
    python -m unittest tools.test_core

Unlike tools.test_tank_switch this has no external dependencies and does not
need a game ROM.
"""
import hashlib
import json
import os
import shutil
import struct
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from modkit import patch as patch_mod
from modkit import rom as rom_mod
from tools import make_bundle


def _raw_arm9_region():
    region = bytearray(0x1000)
    region[0xB9C:0xBA0] = b"\0\0\0\0"
    region[0xBA4:0xBA8] = rom_mod.NITRO_SDK_MAGIC
    return region


class RomTests(unittest.TestCase):
    def test_is_raw_arm9_needs_magic_and_zero_comp_static_end(self):
        region = _raw_arm9_region()
        self.assertTrue(rom_mod.is_raw_arm9(region))

        region[0xB9C:0xBA0] = struct.pack("<I", 0x020D1AF8)
        self.assertFalse(rom_mod.is_raw_arm9(region))

        region = _raw_arm9_region()
        region[0xBA4:0xBA8] = b"\0" * 4
        self.assertFalse(rom_mod.is_raw_arm9(region))

    def test_raw_arm9_decode_and_rebuild_round_trip(self):
        rom = bytearray(0x4000 + 0x2000)
        rom[0x4000 + 0xB9C:0x4000 + 0xBA0] = b"\0\0\0\0"
        rom[0x4000 + 0xBA4:0x4000 + 0xBA8] = rom_mod.NITRO_SDK_MAGIC
        struct.pack_into("<I", rom, 0x20, 0x4000)
        struct.pack_into("<I", rom, 0x24, 0x02000800)
        struct.pack_into("<I", rom, 0x28, 0x02000000)
        struct.pack_into("<I", rom, 0x2C, 0x2000)

        image = bytearray(rom_mod.decode_image(rom))
        self.assertEqual(image, rom[0x4000:0x6000])
        image[0x1000:0x1004] = b"\x01\x02\x03\x04"

        rebuilt, info = rom_mod.rebuild_rom(rom, image)
        self.assertEqual(info["raw"], True)
        self.assertEqual(len(rebuilt), len(rom))
        self.assertEqual(rebuilt[:0x4000], rom[:0x4000])
        self.assertEqual(rebuilt[0x4000:0x6000], image)
        self.assertEqual(rom_mod.decode_image(rebuilt), bytes(image))

    def test_update_capacity_grows_field_and_recomputes_crc(self):
        # 0x20001 needs 256 KiB: ((0x20001 - 1).bit_length() - 17) == 1.
        data = bytearray(0x20001)
        data[0x14] = 0
        fixed = rom_mod.update_capacity(data)
        self.assertEqual(fixed[0x14], 1)
        self.assertEqual(
            struct.unpack_from("<H", fixed, 0x15E)[0],
            rom_mod._crc16(fixed[:0x15E]))
        self.assertEqual(rom_mod.update_capacity(fixed), fixed)

        already_fits = bytearray(0x20001)
        already_fits[0x14] = 2
        self.assertEqual(rom_mod.update_capacity(already_fits), bytes(already_fits))


class FeatureMigrationTests(unittest.TestCase):
    def test_retired_layout_is_reverted_by_declared_trigger(self):
        menu = {
            "id": "menu_y",
            "label": "menu",
            "base": 0x02000000,
            "requires": [],
            "runs": [{"offset": 0x02000010, "old": "00", "new": "11"}],
            "retired_runs": [{
                "offset": 0x02000020,
                "old": ["00", "22"],
                "new": "33",
            }],
            "reclaim_when_selected": ["menu_y", "shelf"],
        }
        shelf = {
            "id": "shelf",
            "label": "shelf",
            "base": 0x02000000,
            "requires": [],
            "runs": [{"offset": 0x02000030, "old": "00", "new": "44"}],
        }
        image = bytearray(0x100)
        image[0x20] = 0x22          # retired variant of the menu
        image, done = patch_mod.apply_features(
            image, [menu, shelf], ["shelf"])
        self.assertEqual(image[0x10], 0x11)
        self.assertEqual(image[0x20], 0x00)
        self.assertEqual(image[0x30], 0x44)
        self.assertEqual([d["id"] for d in done], ["menu_y", "shelf"])
        self.assertEqual(done[0]["bytes"], 2)


class GuideAssetTests(unittest.TestCase):
    def test_repo_guide_assets_match_profile_manifest(self):
        guide = os.path.join(ROOT, "vendor", "mm3_guide")
        with open(os.path.join(guide, "profile_manifest.json"),
                  encoding="utf-8-sig") as fp:
            profile = json.load(fp)
        for name, row in profile["assets"].items():
            path = os.path.join(guide, row["path"])
            with open(path, "rb") as fp:
                data = fp.read()
            self.assertEqual(
                (len(data), hashlib.sha256(data).hexdigest()),
                (row["bytes"], row["sha256"]),
                msg=name)

    def test_bundle_normalizes_crlf_guide_asset(self):
        payload = b'{\n  "61696": {"cell": "00"}\n}\n'
        row = {
            "path": "assets/ui_glyphs.json",
            "bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
        }
        tmp = tempfile.mkdtemp()
        try:
            dest = os.path.join(tmp, "app")
            guide = os.path.join(dest, "vendor", "mm3_guide")
            os.makedirs(os.path.join(guide, "assets"))
            with open(os.path.join(guide, "profile_manifest.json"), "w",
                      encoding="utf-8") as fp:
                json.dump({"assets": {"ui_glyphs.json": row}}, fp)
            asset = os.path.join(guide, "assets", "ui_glyphs.json")
            with open(asset, "wb") as fp:
                fp.write(payload.replace(b"\n", b"\r\n"))

            make_bundle.normalize_guide_assets(dest)
            with open(asset, "rb") as fp:
                self.assertEqual(fp.read(), payload)

            with open(asset, "wb") as fp:
                fp.write(payload + b"broken")
            with self.assertRaises(SystemExit):
                make_bundle.normalize_guide_assets(dest)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
