# -*- coding: utf-8 -*-
"""生成一个"发布版本文件夹"：ROM + 金手指.txt + 贡献者及功能说明.txt

用法示例：
    python tools/make_release.py \
        --rom 纯净ROM.nds --version 1.2 \
        --features 8dir_axis_collision,low_encounter \
        --guide "<图鉴补丁目录>" \
        --outdir C:\\Games\\MM3

产物（与 1.1 版本同样的结构）：
    <outdir>/重装机兵3(1.2)-汉化-<标签>/
        重装机兵3(1.2)-汉化-<标签>.nds
        金手指.txt
        贡献者及功能说明.txt
"""
import argparse
import datetime
import hashlib
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modkit import cli as cli_mod
from modkit import guide as guide_mod
from modkit import patch as patch_mod
from modkit import rom as rom_mod

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE = os.path.join(ROOT, "templates", "说明.txt.tmpl")
CHEATS = os.path.join(ROOT, "data", "cheats_common.txt")

DEFAULT_CREDITS = """  · 主角功能（八方向、逐轴碰撞、追随者动画、传送修复、遇敌曲线、
    跨车装备/共享货架、战车掉落选货架、战车菜单 Y 切换/SELECT 整理）：本仓库作者
  · 另一位不愿具名的大佬：多个版本的功能与测试
  · 图鉴与调查补丁：匿名大佬开发（本包按原作者安装器合成，版权归原作者）
  · 图鉴显示修复、副屏 OAM 快照方案、悬赏页恢复正常、一键兼容引擎：
    叶洛洛完善"""

DEFAULT_HOMEPAGE = """https://wwazj.lanzouc.com/b00wo14gfe
  密码:37cl"""


def build_folder_name(version, tag):
    return "重装机兵3(%s)-汉化-%s" % (version, tag)


def main(argv=None):
    ap = argparse.ArgumentParser(description="生成版本发布文件夹")
    ap.add_argument("--rom", required=True, help="纯净底本 ROM")
    ap.add_argument("--version", required=True, help="版本号，如 1.2")
    ap.add_argument("--tag",
                    default="斜向移动_遇敌优化_2R对话框_图鉴修复_共享货架_掉落装载_战车菜单",
                    help="文件夹/文件名里的功能标签")
    ap.add_argument("--features",
                    default="compatify,8dir_axis_collision,low_encounter,"
                            "guide_2r_catalog,cross_vehicle_equip,vehicle_drop_shelf,"
                            "tank_menu_y_switch",
                    help="逗号分隔的功能 id")
    ap.add_argument("--guide", default="", help="（兼容保留）外部第三方补丁目录；默认用内置包")
    ap.add_argument("--outdir", required=True, help="版本文件夹放在哪个目录下")
    ap.add_argument("--credits", default=DEFAULT_CREDITS)
    ap.add_argument("--homepage", default=DEFAULT_HOMEPAGE)
    ap.add_argument("--force", action="store_true", help="目标文件夹已存在时删除重建")
    args = ap.parse_args(argv)

    features = patch_mod.load_features()
    by_id = {f["id"]: f for f in features}
    selected = [s.strip() for s in args.features.split(",") if s.strip()]
    unknown = [s for s in selected if s not in by_id]
    if unknown:
        raise SystemExit("未知功能：%s" % ", ".join(unknown))

    base = rom_mod.read_rom(args.rom)
    print("输入：%s（%d 字节）" % (args.rom, len(base)))
    if args.guide:
        base = cli_mod._run_guide(args.guide, base, print)
        print("图鉴补丁已安装（%d 字节）" % len(base))
    elif patch_mod.bundles_of(features, selected):
        base = guide_mod.install(base, print)

    image = rom_mod.decode_image(base)
    image, _ = patch_mod.apply_features(image, features, selected)
    out_bytes, info = rom_mod.rebuild_rom(base, image)
    print("镜像 %d 字节，压缩区 a=0x%X C=0x%X" % (len(image), info["a"], info["c"]))

    folder = build_folder_name(args.version, args.tag)
    outdir = os.path.join(args.outdir, folder)
    if os.path.isdir(outdir):
        if not args.force:
            raise SystemExit("目标文件夹已存在：%s（加 --force 覆盖）" % outdir)
        shutil.rmtree(outdir)
    os.makedirs(outdir)

    rom_name = folder + ".nds"
    rom_path = os.path.join(outdir, rom_name)
    with open(rom_path, "wb") as fp:
        fp.write(out_bytes)
    digest = hashlib.sha256(out_bytes).hexdigest().upper()

    # 金手指：只保留代码
    shutil.copyfile(CHEATS, os.path.join(outdir, "金手指.txt"))

    # 功能说明
    lines = []
    for i, fid in enumerate(selected, 1):
        f = by_id[fid]
        lines.append("  %d. %s" % (i, f["label"]))
        if f.get("description"):
            lines.append("     " + f["description"])
    if patch_mod.bundles_of(features, selected) and "guide_2r_catalog" not in selected:
        lines.append("  %d. 图鉴与调查（第三方）" % (len(selected) + 1))
        lines.append("     双屏图鉴、二代式字体与对话框、X 详情、L/R 分类、A 键动作循环、"
                     "普通地图空查气泡。")
    text = open(TEMPLATE, encoding="utf-8").read()
    text = (text.replace("{{VERSION}}", args.version)
                .replace("{{DATE}}", datetime.date.today().isoformat())
                .replace("{{FEATURES}}", "\n".join(lines) if lines else "  （无）")
                .replace("{{CREDITS}}", args.credits)
                .replace("{{HOMEPAGE}}", args.homepage)
                .replace("{{SHA256}}", digest))
    with open(os.path.join(outdir, "贡献者及功能说明.txt"), "w", encoding="utf-8") as fp:
        fp.write(text)

    print("输出目录：%s" % outdir)
    print("  %s" % rom_name)
    print("  金手指.txt")
    print("  贡献者及功能说明.txt")
    print("SHA-256：%s" % digest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
