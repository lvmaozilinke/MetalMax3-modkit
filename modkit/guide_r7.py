# -*- coding: utf-8 -*-
"""Non-resident R7 guide release candidate for the independently verified MM3 base.

Do not infer compatibility from the title, a single hook, or a ROM filename.
Old V2/LatePark installations keep their original installer and upgrade route.
"""
import json
import struct
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from . import compat, pack, rom

STOCK_SHA = "490d2c5ca20a7386333e5802f97bb624059aaddf0870730679ff40977eb9fab4"
NEX_INPUT_SHA = '3435c83a50ea91ca026230e173ed09b64603c3a4219af6b52c78aa9db5c71de2'
BANK = 0x1020
SURVEY_SITE = 0x206592e - 0x02000000
HELP_SITE = 0x206bef8 - 0x02000000
REFERENCE_PACK_END = 0x020D2B20
PAYLOAD = Path(__file__).resolve().parents[1] / "data" / "guide_scene_r7.zip"
PAYLOAD_SHA = 'cb6f2253356e2790248e40ac4788144f382c961133a6ac70006128a4ee5ac6eb'


def _sha(data):
    return sha256(data).hexdigest()


def _payload():
    try:
        raw = PAYLOAD.read_bytes()
        if _sha(raw) != PAYLOAD_SHA:
            raise ValueError("R7 安装数据校验失败，未覆盖 ROM。")
        z = ZipFile(BytesIO(raw))
        try:
            return z, json.loads(z.read("manifest.json"))
        except Exception:
            z.close()
            raise
    except (BadZipFile, OSError, KeyError) as exc:
        raise ValueError("缺少或无法读取 R7 安装数据，未覆盖 ROM。") from exc


def _validate(data, m, image):
    nds, _ = compat._vendor_modules()
    from ndspy import fnt
    n = nds.NintendoDSRom(data)
    if (len(n.files) != 1824 or _sha(bytes(fnt.save(n.filenames))) != m["fnt"]
            or _sha(n.arm7) != m["arm7"] or _sha(n.arm9OverlayTable) != m["ov9"]
            or _sha(n.arm7OverlayTable) != m["ov7"]):
        raise ValueError("R7 ROM 目录或引擎结构不匹配，未覆盖 ROM。")
    for key, (name, expected) in m["files"].items():
        fid = int(key)
        if n.filenames.filenameOf(fid) != name or _sha(n.files[fid]) != expected:
            raise ValueError("R7 资源校验失败：%s，未覆盖 ROM。" % name)
    normalized = bytearray(image)
    _, size, region = rom.rom_region(data)
    packed_end, = struct.unpack_from("<I", region, pack.DEST_FIELD_OFF)
    if packed_end != pack.BASE + size:
        raise ValueError("R7 ARM9 压缩区边界不匹配，未覆盖 ROM。")
    # This boot word is rewritten by the NDS writer when compressed size changes.
    # All other instructions, ITCM, DTCM, and the file directory still match the release.
    struct.pack_into("<I", normalized, pack.DEST_FIELD_OFF, REFERENCE_PACK_END)
    for i, old, new in m["runs"]:
        old, new = bytes.fromhex(old), bytes.fromhex(new)
        cur = normalized[i:i+len(old)]
        if cur not in (old, new):
            raise ValueError("R7 功能位点不匹配：%08X，未覆盖 ROM。" % (0x02000000+i))
        normalized[i:i+len(old)] = old
    digest = _sha(normalized)
    nex = m.get("nex")
    if digest != m["image"] and (nex is None or digest != nex["output"]):
        raise ValueError("R7 ARM9 校验失败，未覆盖 ROM。")
    if nex is not None and _entry_points(n) != nex["entry"]:
        raise ValueError("R7 引擎加载地址校验失败，未覆盖 ROM。")
    if nex is not None and digest == nex["output"] and _nex_file_digest(n) != nex["output_files"]:
        raise ValueError("已装 NEX R7 的依赖校验失败，未覆盖 ROM。")


def _bank_prefix(data):
    if len(data) < 0x50:
        return b""
    fat, size = struct.unpack_from("<II", data, 0x48)
    if size < 64 or fat < 0x200 or fat > len(data)-64:
        return b""
    start, end = struct.unpack_from("<II", data, fat + 56)
    if start < fat + size or end > len(data) or end < start + BANK + 32:
        return b""
    return bytes(data[start+BANK:start+BANK+32])



def _nex_shape(data, image):
    """Normalize the one compressor metadata word, never game instructions."""
    _, size, region = rom.rom_region(data)
    if struct.unpack_from("<I", region, pack.DEST_FIELD_OFF)[0] != pack.BASE + size:
        return None
    value = bytearray(image)
    struct.pack_into("<I", value, pack.DEST_FIELD_OFF, REFERENCE_PACK_END)
    return _sha(value)


def _entry_points(n):
    return [n.arm9EntryAddress, n.arm9RamAddress, n.arm7EntryAddress, n.arm7RamAddress]


def _nex_file_digest(n):
    files = sha256()
    for i, f in enumerate(n.files):
        if i != 8:  # Independent archive: keep it untouched rather than enforcing its contents.
            files.update(sha256(f).digest())
    return files.hexdigest()


def _check_nex_source(n, m):
    from ndspy import fnt
    info = m["nex"]
    if (len(n.files) != 1824 or _entry_points(n) != info["entry"]
            or _sha(bytes(fnt.save(n.filenames))) != m["fnt"]
            or _sha(n.arm7) != m["arm7"] or _sha(n.arm7OverlayTable) != m["ov7"]
            or _sha(n.arm9OverlayTable) != m["ov9"] or _nex_file_digest(n) != info["files"]):
        raise ValueError("NEX 的 R7 依赖校验失败，未覆盖 ROM。")

def prepare(data, *, install_fresh):
    """Return R7 bytes, or None to leave the previous installer route unchanged."""
    if data[12:16] != b"BM9J":
        return None
    # Avoid requiring the R7 payload for inputs that are plainly neither R7 nor its pinned base.
    # The fixed probe signatures are populated by the payload generator for this release.
    prefix = _bank_prefix(data)
    image = rom.decode_image(data)
    fresh_stock = install_fresh and _sha(data) == STOCK_SHA
    fresh_nex = (install_fresh and not fresh_stock
                 and _nex_shape(data, image) == NEX_INPUT_SHA)
    fresh = fresh_stock or fresh_nex
    survey_match = image[SURVEY_SITE:SURVEY_SITE+4] == SURVEY_SIGNATURE
    if not (fresh or survey_match or prefix == BANK_SIGNATURE):
        return None
    z, manifest = _payload()
    with z:
        if not fresh:
            _validate(data, manifest, image)
            return bytes(data)
        nds, _ = compat._vendor_modules()
        n = nds.NintendoDSRom(data)
        if fresh_nex:
            _check_nex_source(n, manifest)
        n.arm9 = z.read("nex-arm9.bin" if fresh_nex else "arm9.bin")
        for k in manifest["files"]:
            n.files[int(k)] = z.read("fid-"+k+".bin")
        out = bytes(n.save())
        _validate(out, manifest, rom.decode_image(out))
        return out


SURVEY_SIGNATURE = bytes.fromhex("97f781f8")
BANK_SIGNATURE = bytes.fromhex("f0b581b004461c4dee6a1c4fe019314630220bf025f870696061ae6c184fe019")


def rebuild_if_installed(data, image):
    """Use the DS-native backward-LZ writer for R7; return None on the old route.

    The legacy fixed-size writer can pass its Python decoder yet boot to a white
    screen on R7. Keep its behavior for older packages, not for the R7 image.
    """
    if prepare(data, install_fresh=False) is None:
        return None
    previous = rom.decode_image(data)
    if previous == image:
        return bytes(data)
    nds, _ = compat._vendor_modules()
    n = nds.NintendoDSRom(data)
    code = n.loadArm9()
    main = code.sections[0]
    size = len(main.data)
    if (len(code.sections) != 3 or len(image) != len(previous)
            or bytes(main.data) != previous[:size] or image[size:] != previous[size:]):
        raise ValueError("R7 ARM9 分段改动超出已验证范围，未覆盖 ROM。")
    main.data = bytes(image[:size])
    n.arm9 = bytes(code.save(compress=True))
    out = bytes(n.save())
    rebuilt = bytearray(rom.decode_image(out))
    at = pack.DEST_FIELD_OFF
    rebuilt[at:at+4] = image[at:at+4]
    if rebuilt != image:
        raise ValueError("R7 ARM9 重打包自检失败，未覆盖 ROM。")
    if prepare(out, install_fresh=False) is None:
        raise ValueError("R7 重打包后标记丢失，未覆盖 ROM。")
    return out
