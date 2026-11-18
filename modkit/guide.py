# -*- coding: utf-8 -*-
"""内置的第三方「图鉴与调查」补丁包调用。

补丁由匿名开发者提供，原样收录在 vendor/mm3_guide/。它要求输入 ROM 正好 64MiB、
且是未安装图鉴的同一汉化底本；因此这里先补齐到 64MiB，再调用它的安装器，
最后把安装结果交回给上层（后续可以继续叠加本工具箱的功能）。
"""
import os
import subprocess
import sys
import tempfile

from . import rom as rom_mod

VENDOR_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "vendor", "mm3_guide")
INSTALLER = os.path.join(VENDOR_DIR, "install_mm3_patch.py")


class GuideIncompatible(Exception):
    """第三方补丁拒绝了这份 ROM（异版底本、容器布局不同等）。"""


def available():
    return os.path.isfile(INSTALLER)


def install(rom_bytes, log=print):
    """调用第三方安装器，返回安装后的 ROM 字节。"""
    if not available():
        raise SystemExit("内置图鉴补丁缺失（vendor/mm3_guide/install_mm3_patch.py）")

    # 先认底本：图鉴补丁只支持这一份汉化底本（ARM9 镜像指纹一致）
    try:
        image = rom_mod.decode_image(rom_bytes)
    except Exception:
        image = None
    if image is not None:
        fp = rom_mod.arm9_fingerprint(image)
        if fp != rom_mod.SUPPORTED_ARM9_SHA256:
            raise GuideIncompatible(
                "这不是图鉴补丁支持的汉化底本（ARM9 指纹 %s…）。"
                "常见原因是英文翻译版或其它汉化版本；请改用原汉化底本。" % fp[:16])
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "in.nds")
        dst = os.path.join(tmp, "out.nds")
        with open(src, "wb") as fp:
            prepared, note = rom_mod.normalize_for_guide(rom_bytes)
            if note:
                log("  | 底本规整：%s" % note)
            fp.write(prepared)
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        cmd = [sys.executable, "-B", INSTALLER, src, "--output", dst]
        proc = subprocess.run(cmd, cwd=VENDOR_DIR, env=env, capture_output=True,
                              text=True, encoding="utf-8", errors="replace")
        for line in (proc.stdout or "").strip().splitlines()[-4:]:
            log("  | " + line)
        if proc.returncode != 0 or not os.path.isfile(dst):
            raw = chr(10).join(filter(None, [proc.stdout or "", proc.stderr or ""])).strip()
            lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
            reason = ""
            for ln in lines:
                if "停止" in ln or "不兼容" in ln or "不匹配" in ln:
                    reason = ln
                    break
            if not reason and lines:
                reason = lines[-1]
            raise GuideIncompatible(reason or ("返回码 %d" % proc.returncode))
        with open(dst, "rb") as fp:
            data = fp.read()
    log("图鉴与调查补丁已安装（%d 字节）" % len(data))
    return data
