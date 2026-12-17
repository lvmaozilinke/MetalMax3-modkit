# -*- coding: utf-8 -*-
"""命令行入口：python -m modkit.cli --rom 原版.nds --out 输出.nds --features a,b

可选 --guide <第三方图鉴补丁目录>：先调用该目录里的 install_mm3_patch.py 安装图鉴，
再在它的输出上叠加本工具的功能（顺序很重要：图鉴要求"未安装图鉴的底本"）。
"""
import argparse
import os
import subprocess
import sys
import tempfile

from . import guide as guide_mod
from . import patch as patch_mod
from . import restore as restore_mod
from . import rom as rom_mod


def _run_guide(installer_dir, rom_bytes, log):
    """调用第三方图鉴安装器，返回安装后的 ROM 字节。"""
    script = os.path.join(installer_dir, "install_mm3_patch.py")
    if not os.path.isfile(script):
        raise SystemExit("找不到 %s" % script)
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "in.nds")
        dst = os.path.join(tmp, "out.nds")
        with open(src, "wb") as fp:
            fp.write(rom_mod.pad_to_64m(rom_bytes))
        cmd = [sys.executable, "-B", script, src, "--output", dst]
        log("  调用第三方安装器：%s" % " ".join(cmd[1:]))
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        proc = subprocess.run(cmd, cwd=installer_dir, env=env,
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        tail = (proc.stdout or "").strip().splitlines()[-3:]
        for line in tail:
            log("  | " + line)
        if proc.returncode != 0 or not os.path.isfile(dst):
            raise SystemExit("图鉴安装失败（返回码 %d）" % proc.returncode)
        with open(dst, "rb") as fp:
            return fp.read()


def _restore_mode(args, features, log):
    """复原模式：--restore <id|all>，从 .mm3restore 备份重建。"""
    data = rom_mod.read_rom(args.rom)
    log("输入：%s（%d 字节）" % (args.rom, len(data)))
    if args.restore.strip().lower() in ("all", "*"):
        targets = [None]
    else:
        targets = [s.strip() for s in args.restore.split(",") if s.strip()]
        known = {f["id"] for f in features}
        unknown = [t for t in targets if t not in known]
        if unknown:
            raise SystemExit("未知功能：%s" % ", ".join(unknown))

    result = data
    for fid in targets:
        result, notes = restore_mod.restore(result, args.rom, fid, features, log=log)
        for note in notes:
            log("  " + note)

    try:
        with open(args.out, "wb") as fp:
            fp.write(result)
    except OSError as exc:
        raise SystemExit("无法写入输出文件：%s\n  %s" % (args.out, exc))
    log("输出：%s（%d 字节）" % (args.out, len(result)))
    return 0


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="MM3 汉化版 ROM 补丁工具箱")
    ap.add_argument("--rom", help="输入 ROM")
    ap.add_argument("--out", help="输出 ROM")
    ap.add_argument("--features", default="", help="逗号分隔的功能 id")
    ap.add_argument("--guide", default="", help="第三方图鉴补丁目录（可选）")
    ap.add_argument("--list", action="store_true", help="列出可用功能")
    ap.add_argument("--allow-guide-failure", action="store_true",
                    help="图鉴补丁不兼容时，跳过它继续安装其它功能")
    ap.add_argument("--restore", default="",
                    help="复原模式：all 或逗号分隔的功能 id，从 .mm3restore 备份重建")
    args = ap.parse_args(argv)

    features = patch_mod.load_features()
    if args.restore and args.rom and args.out:
        return _restore_mode(args, features, log=print)
    if args.list or not (args.rom and args.out):
        for f in features:
            print("%-26s %s" % (f["id"], f["label"]))
        return 0 if args.list else 2

    def log(msg):
        print(msg)

    base = rom_mod.read_rom(args.rom)
    source_bytes = bytes(base)          # 复原备份要用打补丁前的那份
    log("输入：%s（%d 字节）" % (args.rom, len(base)))

    selected = [s.strip() for s in args.features.split(",") if s.strip()]
    if args.guide:
        base = _run_guide(args.guide, base, log)
        log("图鉴补丁已安装（%d 字节）" % len(base))
    if args.guide:
        # Explicit third-party override retains the old CLI behavior.
        image, done = patch_mod.apply_features(rom_mod.decode_image(base), features, selected)
        out, _info = rom_mod.rebuild_rom(base, image)
    else:
        try:
            out, done = patch_mod.install_pipeline(
                base, features, selected, log, compat=("compatify" in selected))
        except guide_mod.GuideIncompatible as exc:
            log("图鉴与调查补丁安装失败：%s" % exc)
            log("请使用受支持的中文底本；如仅需其它功能，可取消勾选图鉴。")
            if not args.allow_guide_failure:
                raise SystemExit("已停止。加 --allow-guide-failure 可跳过图鉴、只装其它功能。")
            log("按 --allow-guide-failure 继续，跳过图鉴补丁。")
            skipped = {f["id"] for f in features if f.get("bundle") == "guide"}
            selected = [fid for fid in selected if fid not in skipped]
            out, done = patch_mod.install_pipeline(base, features, selected, log)
    for item in done:
        if not item.get("bundle"):
            if item["bytes"]:
                log("已应用：%s（%d 字节）" % (item["label"], item["bytes"]))
            else:
                log("已安装，跳过：%s" % item["label"])

    try:
        with open(args.out, "wb") as fp:
            fp.write(out)
    except OSError as exc:
        raise SystemExit(
            "无法写入输出文件：%s\n  %s\n可能原因：该位置不可写、磁盘已满，或工具所在文件夹是「低完整性」目录。\n"
            "处理办法：换一个可写位置（例如桌面或 D 盘根目录），或把整个工具箱复制到 C 盘普通目录后重跑。"
            % (args.out, exc))
    log("输出：%s（%d 字节）" % (args.out, len(out)))
    restore_mod.save_backup(args.rom, source_bytes, args.out, selected,
                            "compatify" in selected, out, log)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
