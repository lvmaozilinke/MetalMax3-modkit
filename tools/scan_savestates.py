# -*- coding: utf-8 -*-
"""扫描即时存档（.mlN）里携带的图鉴驻留段。

即时存档会把 4MB 主 RAM（0x02000000 起）整块存下来，图鉴驻留段
（运行时 0x02118454）就在其中 —— 也就是说：
**用旧版本存的即时存档，会把旧版本的图鉴代码一起带回来，覆盖掉 ROM 里的新代码。**

本脚本对每个 .mlN：
  · 定位驻留段头签名，报告其运行地址
  · 判断该驻留段属于哪一代 OAM 方案（G1 / G2 / G3）
  · 核对 4 组显示修复是否就位
"""
import glob
import hashlib
import os
import sys

sys.path.insert(0, r"C:\Games\MM3\mm3-modkit")
sys.path.insert(0, r"C:\Games\MM3\mm3-modkit\vendor\mm3_guide")

import install_mm3_patch as gpatch

RAM_OFF = 0x24            # melonDS 存档：文件头 0x24 之后是 RAM
RAM_SIZE = 0x400000       # 4 MB
BASE = 0x02000000

RES_HEAD = bytes.fromhex("f0b581b004461c4dee6a1c4fe0193146")
RES_LEN = 176352

GROUPS = [
    ("OAM", gpatch._CATALOG_OAM_HOTFIX),
    ("BG2", gpatch._CATALOG_TILE_BASE_FIX),
    ("BG3", gpatch._CATALOG_GRAPHICS_FIX),
    ("VRAM", gpatch._CATALOG_TEXT_VRAM_FIX),
]

OAM_G1 = bytes.fromhex("02273f02")
OAM_G2 = bytes.fromhex("f02700bf")


def oam_gen(seg):
    if seg.find(OAM_G2) >= 0:
        return "G2", "strb 240（旧方案）"
    if seg.find(OAM_G1) >= 0:
        return "G1", "strh（有害方案）"
    if seg[0x78DC:0x78E0] == bytes.fromhex("22f03afe"):
        return "G3", "整块快照/还原（正解）"
    return "??", "认不出"


def check(path):
    data = open(path, 'rb').read()
    ram = data[RAM_OFF:RAM_OFF + RAM_SIZE]
    pos = ram.find(RES_HEAD)
    name = os.path.basename(path)
    head = "%-58s %d 字节" % (name, len(data))
    if pos < 0:
        print("%s\n    ★ 没有图鉴驻留段" % head)
        return
    seg = ram[pos:pos + RES_LEN]
    gen, note = oam_gen(seg)
    missing = {}
    for gname, group in GROUPS:
        miss = 0
        for offset, _b, after in group:
            want = bytes.fromhex(after)
            if seg[offset:offset + len(want)] != want:
                miss += 1
        missing[gname] = (miss, len(group))
    total_miss = sum(v[0] for v in missing.values())
    print("%s" % head)
    print("    驻留段 @RAM+0x%X（运行时 0x%08X）  sha=%s"
          % (pos, BASE + pos, hashlib.sha256(seg).hexdigest().upper()[:16]))
    print("    OAM=%s(%s)  修复缺失: %s"
          % (gen, note,
             "、".join("%s %d/%d" % (k, v[0], v[1]) for k, v in missing.items() if v[0])
             or "无"))


def main():
    dirs = sys.argv[1:] or [r"C:\Games\MM3\重装机兵3(1.4)-汉化-斜向移动_遇敌优化_2R对话框_图鉴修复_共享货架_掉落装载"]
    for d in dirs:
        print("=" * 78)
        print("目录：%s" % d)
        files = sorted(glob.glob(os.path.join(d, "*.ml*")))
        if not files:
            print("  （没有 .mlN 即时存档）")
        for f in files:
            check(f)
        print()


if __name__ == "__main__":
    main()
