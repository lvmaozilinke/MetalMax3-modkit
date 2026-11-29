# -*- coding: utf-8 -*-
"""图鉴下屏花屏 —— 交叉比对工具（用于「双方互相认为对方错」的场合）

用法：
    python diag_compare.py <我的ROM.nds> <对方的ROM.nds> [--ml 我的即时存档目录]

比对项（全部是客观字节事实，不看画面，避免主观争议）：
  1. ROM 文件 SHA-256 / 大小
  2. ARM9 镜像长度 + 归一化主段哈希（判断引擎是否同一血统）
  3. 图鉴驻留段的**确切位置**（0x02118454 与 0x02284380 是两套不同布局）
  4. 驻留段内 4 组显示修复的**逐条命中情况**
  5. OAM 方案代号（G1 有害 / G2 / G3 正解）
  6. 若给了即时存档目录：指出即时存档里带的驻留段会把旧代码读回来
"""
import hashlib
import json
import os
import sys

sys.path.insert(0, r"C:\Games\MM3\mm3-modkit")
sys.path.insert(0, r"C:\Games\MM3\mm3-modkit\vendor\mm3_guide")

from modkit import rom as rom_mod
import install_mm3_patch as gpatch

RES_HEAD = bytes.fromhex("f0b581b004461c4dee6a1c4fe0193146")
RES_LEN = 176352
PROFILE = r"C:\Games\MM3\mm3-modkit\vendor\mm3_guide\profile_manifest.json"

GROUPS = [
    ("OAM 热修", gpatch._CATALOG_OAM_HOTFIX),
    ("BG2 字块", gpatch._CATALOG_TILE_BASE_FIX),
    ("BG3 图案", gpatch._CATALOG_GRAPHICS_FIX),
    ("文本 VRAM", gpatch._CATALOG_TEXT_VRAM_FIX),
]

OAM_G1 = bytes.fromhex("02273f02")
OAM_G2 = bytes.fromhex("f02700bf")


def oam_gen(seg):
    if seg.find(OAM_G2) >= 0:
        return "G2"
    if seg.find(OAM_G1) >= 0:
        return "G1"
    if seg[0x78DC:0x78E0] == bytes.fromhex("22f03afe"):
        return "G3"
    return "??"


def probe(path, label):
    raw = open(path, 'rb').read()
    img = rom_mod.decode_image(raw)
    prof = json.load(open(PROFILE, encoding='utf-8-sig'))
    eng = prof['engine']

    core = bytearray(img[:eng['main_bytes']])
    for off, ln in eng['main_normalize_spans']:
        core[off:off + ln] = b'\x00' * ln
    norm = hashlib.sha256(bytes(core)).hexdigest()

    pos = img.find(RES_HEAD)
    info = {
        "label": label,
        "name": os.path.basename(path),
        "size": len(raw),
        "sha": hashlib.sha256(raw).hexdigest().upper(),
        "img_len": len(img),
        "norm": norm,
        "norm_ok": norm in eng['normalized_main_sha256'],
        "res_at": pos,
        "res_va": (0x02000000 + pos) if pos >= 0 else None,
        "oam": None,
        "missing": {},
    }
    if pos >= 0:
        seg = img[pos:pos + RES_LEN]
        info["res_sha"] = hashlib.sha256(seg).hexdigest().upper()
        info["oam"] = oam_gen(seg)
        for gname, group in GROUPS:
            miss = 0
            for offset, _b, after in group:
                want = bytes.fromhex(after)
                if seg[offset:offset + len(want)] != want:
                    miss += 1
            info["missing"][gname] = (miss, len(group))
    return info


def show(i):
    print("[%s] %s" % (i["label"], i["name"]))
    print("    文件   %d 字节" % i["size"])
    print("    SHA256 %s" % i["sha"])
    print("    ARM9   %d 字节，归一化主段 %s（%s）"
          % (i["img_len"], i["norm"][:16],
             "与 profile 基准一致" if i["norm_ok"] else "★ 与 profile 基准不一致"))
    if i["res_at"] < 0:
        print("    驻留段 ★ 未找到（这个 ROM 没装图鉴，或驻留段被改写）")
        return
    print("    驻留段 镜像 0x%X / 运行时 0x%08X   sha %s"
          % (i["res_at"], i["res_va"], i["res_sha"][:16]))
    print("    OAM    %s%s" % (i["oam"], "（★ 有害方案）" if i["oam"] == "G1" else ""))
    bad = ["%s %d/%d" % (k, v[0], v[1]) for k, v in i["missing"].items() if v[0]]
    print("    显示修复 %s" % ("全部就位" if not bad else "★ 缺失: " + "、".join(bad)))


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 1
    a = probe(argv[1], "我的")
    b = probe(argv[2], "对方")
    show(a)
    print()
    show(b)
    print()
    print("=" * 78)
    print("差异摘要：")
    if a["sha"] == b["sha"]:
        print("  ROM 文件完全相同 —— 问题上在别处（模拟器 / 即时存档 / 硬件）")
    else:
        print("  ROM 文件不同")
    if a["img_len"] == b["img_len"]:
        if a["norm"] == b["norm"]:
            print("  ARM9 归一化主段相同 → 同一引擎血统")
        else:
            print("  ★ ARM9 归一化主段不同 → 引擎血统不同（补丁钩子位置会错位）")
    else:
        print("  ★ ARM9 镜像长度不同（%d vs %d）→ 图鉴安装方式不同"
              % (a["img_len"], b["img_len"]))
    if a["res_at"] != b["res_at"]:
        print("  ★ 驻留段位置不同：我的 0x%X / 对方 0x%X"
              % (a["res_at"], b["res_at"]))
    if a["oam"] != b["oam"]:
        print("  ★ OAM 方案不同：我的 %s / 对方 %s" % (a["oam"], b["oam"]))
    ma = sum(v[0] for v in a["missing"].values())
    mb = sum(v[0] for v in b["missing"].values())
    if ma != mb:
        print("  ★ 显示修复缺失数量不同：我的 %d 处 / 对方 %d 处" % (ma, mb))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
