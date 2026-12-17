# -*- coding: utf-8 -*-
"""MM3 汉化版 ROM 补丁工具箱 —— ROM 读取、ARM9 解码/重打包。

NDS 卡带的 ARM9 区通常是"明文引导桩 + 反向 LZ77 压缩块"。这里只做两件事：
  * decode_rom()  把 ROM 里的 ARM9 区解成内存镜像（0x02000000 起）
  * rebuild_rom() 把改过的镜像重新压缩回 ROM（保持区大小不变）
"""
import struct

from . import pack


NITRO_SDK_MAGIC = b"\x21\x06\xc0\xde"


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


def _crc16(data):
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return crc & 0xFFFF


def update_capacity(rom):
    """让 NDS 头部的设备容量字段覆盖整个文件大小。

    图鉴资源追加到 ROM 末尾后，文件可能越过 64 MiB，而头部 0x14
    仍写着 64 MiB。DeSmuME 会提示“The ROM header is invalid...”。
    该字段表示 (128 KiB) << value；必要时调大并重算头部 CRC16。
    """
    data = bytearray(rom)
    if len(data) < 0x160:
        return bytes(data)
    needed = max(0, (len(data) - 1).bit_length() - 17)
    if needed > data[0x14]:
        data[0x14] = needed
        struct.pack_into("<H", data, 0x15E, _crc16(data[:0x15E]))
    return bytes(data)


def is_raw_arm9(region):
    """判断 ARM9 区是否是未压缩镜像。

    静态重编整合版（如 mm3-静态重置）把完整 ARM9 镜像原样放进 ROM，
    并把 NitroSDK module_params 的 comp_static_end（镜像 0xB9C）清零。
    压缩底本里这个字段是解压目标地址，不会是 0。要求魔数存在，
    避免把损坏的压缩底本误当成未压缩镜像。
    """
    idx = region.find(NITRO_SDK_MAGIC, 0, min(len(region), 0x4000))
    return idx >= 8 and struct.unpack_from("<I", region, idx - 8)[0] == 0


def decode_image(rom):
    """把 ROM 的 ARM9 区解成镜像 bytes（长度即真实 ARM9 镜像大小）。"""
    off, size, region = rom_region(rom)
    if is_raw_arm9(region):
        return bytes(region)
    return pack.decode(region)


def build_region(image, arm9_size, max_chain=512, lazy=True):
    """按启动桩的逆向解压顺序选取首个可装入且不会覆盖未读数据的边界。"""
    tokens = pack._lz77_tokens(image[0x4000:][::-1], max_chain=max_chain, lazy=lazy)
    a = len(image)
    consumed = 0
    for i, token in enumerate(tokens):
        if i % 8 == 0:
            consumed += 1  # flags
        match = token[0] == "M"
        consumed += 2 if match else 1
        a -= token[1] if match else 1
        # At every earlier token boundary the write cursor is strictly
        # above the read cursor. The final token consumes all remaining input.
        if a + consumed + pack.EXTRA <= arm9_size:
            break
    else:
        raise SystemExit("镜像太大，装不进原 ARM9 区")

    stored = pack._pack_tokens(tokens[:i+1])
    total = arm9_size - a
    extra = total - len(stored)
    if not (pack.EXTRA <= extra <= 255 and total < 1 << 24):
        raise ValueError("ARM9 压缩块尾部超出可编码范围")
    # Include any alignment gap in the skipped footer, keeping dest fixed.
    footer = struct.pack("<II", total | (extra << 24), len(image) - arm9_size)
    out = bytearray(image[:a]) + stored[::-1] + b"\xff" * (extra - 8) + footer
    dest = pack.BASE + arm9_size
    struct.pack_into("<I", out, pack.DEST_FIELD_OFF, dest)
    return bytes(out), {"a": a, "c": total, "slack": 0, "dest": dest}


def rebuild_rom(rom, image):
    """把 image 写回 ROM，返回新的 ROM bytes。

    区大小取 ROM 头里声明的值；写回后校验解码结果与 image 完全一致。
    """
    off, size, original_region = rom_region(rom)
    image = bytes(image)
    if is_raw_arm9(original_region):
        # 未压缩 ARM9：原地写回，保持静态重编整合版的镜像布局。
        if len(image) != len(original_region):
            raise ValueError("未压缩 ARM9 镜像长度变化（%d -> %d），无法原地写回"
                             % (len(original_region), len(image)))
        if image == bytes(original_region):
            return update_capacity(bytes(rom)), {"raw": True, "a": 0, "c": 0, "slack": 0}
        out = bytearray(rom)
        out[off:off + size] = image
        if decode_image(bytes(out)) != image:
            raise SystemExit("重打包自检失败：解码结果与镜像不一致")
        return update_capacity(bytes(out)), {"raw": True, "a": 0, "c": 0, "slack": 0}
    if pack.decode(original_region) == image:
        dest = struct.unpack_from("<I", original_region, pack.DEST_FIELD_OFF)[0] - pack.BASE
        compressed_size = struct.unpack_from("<I", original_region, dest - 8)[0] & 0xFFFFFF
        return update_capacity(bytes(rom)), {
            "a": dest - compressed_size, "c": compressed_size, "slack": size - dest}

    region, info = build_region(image, size)
    back = pack.decode(bytes(region))
    # Decoding returns the image with the destination word updated to the new
    # compressed-block end.  That word is boot-stub metadata, not game data, so
    # the round-trip check must expect the new value instead of the old one.
    expected = bytearray(image)
    struct.pack_into("<I", expected, pack.DEST_FIELD_OFF, info["dest"])
    if back != bytes(expected):
        raise SystemExit("重打包自检失败：解码结果与镜像不一致")
    out = bytearray(rom)
    out[off:off + size] = region
    return update_capacity(bytes(out)), info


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
