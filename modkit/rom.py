# -*- coding: utf-8 -*-
"""MM3 汉化版 ROM 补丁工具箱 —— ROM 读取、ARM9 解码/重打包。

NDS 卡带的 ARM9 区通常是"明文引导桩 + 反向 LZ77 压缩块"。这里只做两件事：
  * decode_rom()  把 ROM 里的 ARM9 区解成内存镜像（0x02000000 起）
  * rebuild_rom() 把改过的镜像重新压缩回 ROM（保持区大小不变）
"""
import struct

from . import pack


def read_rom(path):
    with open(path, "rb") as fp:
        return bytearray(fp.read())


def rom_region(rom):
    """返回 (rom 内偏移, 声明大小, 压缩区字节)。"""
    off, size, region = pack.rom_arm9_region(bytes(rom))
    return off, size, region


def arm9_fingerprint(image):
    import hashlib
    return hashlib.sha256(bytes(image)).hexdigest()


def decode_image(rom):
    """把 ROM 的 ARM9 区解成镜像 bytes（长度即真实 ARM9 镜像大小）。"""
    off, size, region = rom_region(rom)
    return pack.decode(region)


def _compress_suffix(image, a, max_chain=512, lazy=True):
    tail = image[a:]
    tokens = pack._lz77_tokens(tail[::-1], max_chain=max_chain, lazy=lazy)
    stored = pack._pack_tokens(tokens)
    return stored, len(stored) + 9


def build_region(image, arm9_size, max_chain=512, lazy=True):
    """把镜像重新打包成"区大小固定"的压缩区（返回区字节与信息）。"""
    cand = None
    lo, hi = 0x4000, arm9_size
    while lo <= hi:
        mid = (lo + hi) // 2
        stored, total = _compress_suffix(image, mid, max_chain, lazy)
        if mid + total <= arm9_size:
            cand = (mid, stored, total)
            lo = mid + 1
        else:
            hi = mid - 1
    if cand is None:
        raise SystemExit("镜像太大，装不进原 ARM9 区")
    a, stored, total = cand
    p = len(image) - a
    region = stored[::-1] + b"\xff" + struct.pack("<II", total | (pack.EXTRA << 24), p - total)
    assert len(region) == total
    out = bytearray(b"\xff" * arm9_size)
    out[:a] = image[:a]
    out[a:a + total] = region
    return bytes(out), {"a": a, "c": total, "slack": arm9_size - a - total}


def rebuild_rom(rom, image):
    """把 image 写回 ROM，返回新的 ROM bytes。

    区大小取 ROM 头里声明的值；写回后校验解码结果与 image 完全一致。

    镜像没有变化时直接返回原 ROM：重新压缩会引入无意义的物理差异，
    让「全部复原」无法严格等于打补丁前的原文件。
    """
    off, size, original_region = rom_region(rom)
    image = bytes(image)
    if pack.decode(original_region) == image:
        info = _region_info(original_region, len(rom), size)
        if info is not None:
            return bytes(rom), info

    region, info = build_region(image, size)
    back = pack.decode(bytes(region))
    if back != image:
        raise SystemExit("重打包自检失败：解码结果与镜像不一致")
    out = bytearray(rom)
    out[off:off + size] = region
    return bytes(out), info


def _region_info(region, rom_size, arm9_size):
    """从压缩区反推 {a, c, slack}；结构不符时返回 None（走正常重打包）。"""
    try:
        dest = struct.unpack_from("<I", region, pack.DEST_FIELD_OFF)[0] - pack.BASE
        if dest < 8 or dest > len(region):
            return None
        compressed_size = struct.unpack_from("<I", region, dest - 8)[0] & 0xFFFFFF
    except struct.error:
        return None
    if compressed_size <= 0 or dest - compressed_size < 0:
        return None
    return {"a": dest - compressed_size, "c": compressed_size,
            "slack": arm9_size - dest}


CAP = 0x4000000

# 受支持的汉化底本的 ARM9 镜像指纹（允许列表：原 64MiB 底本 + 初稿mod/叶洛洛2.0 扩展底本）
SUPPORTED_ARM9_SHA256 = "087c7a88c54039b498092e24121c23fb9ff2afb7764fde4edda2170d575fe2bb"
SUPPORTED_ARM9_SHA256S = [
    SUPPORTED_ARM9_SHA256,
    "3d3ad1683b616b818af075da51328afd7dff24fdfd14a34d92db51bb3ea3904e",
]


def normalize_for_guide(rom):
    """规整 ROM 交给第三方图鉴安装器。

    原版 64MiB 底本补齐到 64MiB；扩展底本（如叶洛洛2.0，79301480 字节）
    保持原容量不变。安装器已支持无 RSA 块，因此不再强制重建 RSA。
    """
    import struct

    data = bytearray(rom)
    note = ""
    if len(data) < CAP:
        note = "补齐到 64MiB"
        data += bytes([0xFF]) * (CAP - len(data))
    # 允许 >64MiB 的扩展底本原样通过

    rsa = struct.unpack_from("<I", data, 0x1000)[0]
    if 0x4000 <= rsa and rsa + 0x88 <= len(data):
        block = bytes(data[rsa:rsa + 0x88])
        if all(b in (0x00, 0xFF) for b in block):
            return bytes(data), note or "RSA 块已有效"
    # rsa==0（无 RSA 块）是合法情况，安装器已支持，原样返回
    if rsa == 0:
        return bytes(data), note

    candidates = []
    if len(rom) != len(data):
        candidates.append(len(rom))
    candidates.append(len(data) - 0x88)
    for cand in candidates:
        if cand < 0x4000 or cand + 0x88 > len(data):
            continue
        if all(b == 0xFF for b in data[cand:cand + 0x88]):
            struct.pack_into("<I", data, 0x1000, cand)
            data[cand:cand + 0x88] = bytes(0x88)
            note = (note + "；" if note else "") + "重建 RSA 块位置（0x%X）" % cand
            return bytes(data), note

    # 找不到空白区也原样交给安装器（它支持无 RSA 块）
    return bytes(data), note


def pad_to_64m(rom):
    """部分工具（如第三方图鉴补丁）要求 ROM 正好 64MiB。不足时用 0xFF 补齐。"""
    if len(rom) >= 0x4000000:
        return rom
    return bytes(rom) + b"\xff" * (0x4000000 - len(rom))
