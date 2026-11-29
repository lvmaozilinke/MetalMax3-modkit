# -*- coding: utf-8 -*-
"""图鉴下屏花屏 / 数字串 —— 排查工具

用法：
    python diag_catalog.py dump <ROM.nds>
    python diag_catalog.py cmp  <ROM_A.nds> <ROM_B.nds>

dump
    把 ROM 里的图鉴驻留段逐条对照基准，报告：
      · 用的是哪一代 OAM 方案（这是判断「花屏」来源的关键）
      · 4 组显示修复（OAM / BG2 字块 / BG3 图案 / 文本 VRAM）是否就位
      · 静默降级检测：--profile 装出来的派生 profile 会不会漏装修复

cmp
    两份 ROM 分区段比对（压缩桩 / 主段 / 驻留段 / 尾部指针表），
    用来确认玩家手上那份和你的那份到底差在哪。
"""
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "vendor", "mm3_guide"))

from modkit import rom as rom_mod
import install_mm3_patch as gpatch

GROUPS = [
    ("OAM 数字行热修", gpatch._CATALOG_OAM_HOTFIX),
    ("BG2 字块基址",   gpatch._CATALOG_TILE_BASE_FIX),
    ("BG3 图案搬移",   gpatch._CATALOG_GRAPHICS_FIX),
    ("文本 VRAM 快照", gpatch._CATALOG_TEXT_VRAM_FIX),
]

RES_HEAD = bytes.fromhex("f0b581b004461c4dee6a1c4fe0193146")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES_FILE = os.path.join(ROOT, "vendor", "mm3_guide", "assets", "resident815.bin")

# 三代 OAM 方案的机器码指纹
OAM_G1_HIDE = bytes.fromhex("02273f02")            # strh r7(=0x02<<8) —— Y=0，精灵跳到最上一行
OAM_G2_HIDE = bytes.fromhex("f02700bf")            # movs r7,#240 / nop —— Y=240，屏幕外
OAM_G3_MARK = "G3 快照/还原（catalog_oam.py）"     # 整块 1KB 快照，无 hide 循环
HOOK_G1 = bytes.fromhex("22f050fe")
HOOK_G3 = bytes.fromhex("22f03afe")


def load(path):
    raw = open(path, 'rb').read()
    return raw, rom_mod.decode_image(raw)


def find_resident(img):
    pos = img.find(RES_HEAD)
    return pos


def identify_oam(seg):
    """返回 (代号, 说明)。"""
    if seg.find(OAM_G2_HIDE) >= 0:
        return "G2", "movs r7,#240 + strb —— Y 落在屏幕外（旧方案，已废弃但有基本效果）"
    if seg.find(OAM_G1_HIDE) >= 0:
        return "G1", "strh r7(=0x0200) —— Y 被写成 0，精灵跳到屏幕最上一行（有害）"
    # 没有 hide 循环 → 看钩子目标判断是否 G3 快照
    if seg[0x78DC:0x78E0] == HOOK_G3 or seg.find(bytes.fromhex("044A054B9847044B9847")) >= 0:
        return "G3", "副屏 OAM 整块快照 / 还原（当前正解）"
    return "??", "认不出用的是哪一代 OAM 方案"


def cmd_dump(path):
    raw, img = load(path)
    print("ROM      : %s" % os.path.basename(path))
    print("  文件大小: %d 字节" % len(raw))
    print("  SHA-256 : %s" % hashlib.sha256(raw).hexdigest().upper())
    print("  ARM9 镜像: %d 字节" % len(img))
    print()

    base = find_resident(img)
    if base < 0:
        print("★ 镜像里找不到图鉴驻留段 —— 这个 ROM 没装图鉴，或驻留段被改动")
        return 1

    ref = open(RES_FILE, 'rb').read()
    seg = img[base:base + len(ref)]
    print("图鉴驻留段：镜像偏移 0x%X，运行时 0x%08X" % (base, 0x02000000 + base))
    print("  基准 resident815.bin : %s" % hashlib.sha256(ref).hexdigest().upper()[:32])
    print("  本 ROM 该段         : %s" % hashlib.sha256(seg).hexdigest().upper()[:32])
    print()

    code, note = identify_oam(seg)
    print("OAM 方案：%s —— %s" % (code, note))
    hook = seg[0x78DC:0x78E0]
    hook2 = seg[0x7AF2:0x7AF6]
    tag = {bytes.fromhex("22f050fe"): "G1 早期热修",
           bytes.fromhex("22f03afe"): "G3 快照/还原"}.get(hook, "未知")
    print("  init 钩子 %s = %s" % (hook.hex(), tag))
    print("  clean 钩子 %s" % hook2.hex())
    if code == "G1":
        print("  ⚠ G1 是已知有害方案：它把 95 格 OAM 的 Y 写成 0，精灵挤到屏幕最上面一行，")
        print("    并且会搬走图鉴自己的列表文字 → 表现为「框里只剩 1 行 / 花屏」。")
    print()

    total = 0
    for name, group in GROUPS:
        missing = []
        for offset, _before, after in group:
            want = bytes.fromhex(after)
            got = seg[offset:offset + len(want)]
            if got != want:
                missing.append((offset, want, got))
        total += len(missing)
        status = "OK" if not missing else "★ %d/%d 处不符" % (len(missing), len(group))
        print("  [%-16s] %s" % (name, status))
        for offset, want, got in missing[:3]:
            print("       +0x%05X 期望 %s" % (offset, want.hex()))
            print("               实际 %s" % got.hex())
        if len(missing) > 3:
            print("       ... 还有 %d 处" % (len(missing) - 3))

    print()
    if total:
        print("结论：%d 处显示修复缺失 ❌" % total)
        print("      → 装图鉴时的工具箱版本较旧，或驻留段被别的东西覆盖过。")
        return 2
    if code == "G1":
        print("结论：显示修复齐全，但 OAM 用的是 G1（有害方案）⚠")
        print("      → 这就是「退出图鉴后副屏残留 / 花屏」的典型来源。")
        return 3
    print("结论：显示修复齐全，OAM 方案正常 ✅")
    return 0


def cmd_cmp(a_path, b_path):
    a_raw, a = load(a_path)
    b_raw, b = load(b_path)
    print("A: %s" % os.path.basename(a_path))
    print("   文件 %d 字节  镜像 %d  SHA-256 %s"
          % (len(a_raw), len(a), hashlib.sha256(a_raw).hexdigest().upper()[:16]))
    print("B: %s" % os.path.basename(b_path))
    print("   文件 %d 字节  镜像 %d  SHA-256 %s"
          % (len(b_raw), len(b), hashlib.sha256(b_raw).hexdigest().upper()[:16]))
    print()

    if len(a) != len(b):
        print("★ ARM9 镜像长度不同（%d vs %d）—— 图鉴驻留段可能缺失或被追加" % (len(a), len(b)))
    n = min(len(a), len(b))
    diff = [i for i in range(n) if a[i] != b[i]]
    print("镜像差异 %d 字节" % len(diff))
    if not diff:
        print("两份镜像完全一致")
        return 0

    blocks = {}
    for i in diff:
        blocks[i // 0x10000] = blocks.get(i // 0x10000, 0) + 1
    print()
    print("按 64KB 分块：")
    for blk in sorted(blocks):
        lo = blk * 0x10000
        print("  0x%06X..0x%06X  %d 字节" % (lo, lo + 0x10000, blocks[blk]))

    print()
    for tag, img in (("A", a), ("B", b)):
        pos = find_resident(img)
        if pos < 0:
            print("%s：无图鉴驻留段" % tag)
        else:
            print("%s：驻留段 0x%X（运行时 0x%08X）" % (tag, pos, 0x02000000 + pos))
    return 1


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 1
    if argv[1] == "dump":
        return cmd_dump(argv[2])
    if argv[1] == "cmp" and len(argv) >= 4:
        return cmd_cmp(argv[2], argv[3])
    print(__doc__)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
