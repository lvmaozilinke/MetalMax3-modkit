# -*- coding: utf-8 -*-
"""内置的第三方「图鉴与调查」补丁包调用。

补丁由匿名开发者提供，原样收录在 vendor/mm3_guide/。它要求输入 ROM 的
ARM9 引擎与它一致；对资源（字体 / 文本表 / 模型）则用精确 SHA256 判定
底本身份。

开启「一键兼容」后，先由 modkit.compat 把 ROM 归一 / 适配：
  · 容量、卡带ID、ARM9 入口地址、头部 CRC16、RSA 指针
  · 已装旧图鉴的 ROM → 校验旧资料并刷新基础驻留段，不重装 NitroFS
  · 资源被改过（改数值 / 换字体 / 换模型 / 异版汉化）→ 生成派生 profile，
    把资源身份校验降级为结构等价；引擎层校验保持严格
"""
import json
import os
import struct
import subprocess
import sys
import tempfile

from . import guide_r7
from . import rom as rom_mod

VENDOR_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "vendor", "mm3_guide")
INSTALLER = os.path.join(VENDOR_DIR, "install_mm3_patch.py")


class GuideIncompatible(Exception):
    """第三方补丁拒绝了这份 ROM（异版底本、容器布局不同等）。"""


def available():
    return os.path.isfile(INSTALLER)


def _run_installer(src, dst, log, profile_path=None):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    cmd = [sys.executable, "-B", INSTALLER, src, "--output", dst]
    if profile_path:
        cmd += ["--profile", profile_path]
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
        return fp.read()


def prepare(rom_bytes, log=print, compat=False):
    """先准备旧图鉴底本；普通 ARM9 补丁应用后，再调用 finish。"""
    if not available():
        raise SystemExit("内置图鉴补丁缺失（vendor/mm3_guide/install_mm3_patch.py）")

    from .guide_lazy import install as lazy
    try:
        r7 = guide_r7.prepare(rom_bytes, install_fresh=True)
        if r7 is not None:
            log("  | 图鉴 R7：已安装或验证非驻留图鉴，无需旧版安装器")
            return r7
        if lazy.installed(rom_bytes):
            log("  | 已识别并校验已安装的按需图鉴")
            return bytes(rom_bytes)
    except (ValueError, IndexError, KeyError, OSError, struct.error) as exc:
        raise GuideIncompatible(str(exc)) from exc

    profile_path = None
    profile_tmp = None
    try:
        if compat:
            from . import compat as compat_mod
            try:
                result = compat_mod.compatify(rom_bytes, log)
            except compat_mod.CompatError as exc:
                raise GuideIncompatible(str(exc))
            for action in result.actions:
                log("  | 一键兼容：%s" % action)
            rom_bytes = result.rom
            if not result.needs_install:
                log("  | 一键兼容：图鉴已就位，无需重新安装")
                return rom_bytes
            if result.profile is not None:
                profile_tmp = tempfile.NamedTemporaryFile(
                    mode="w", suffix=".json", prefix="mm3_profile_",
                    delete=False, encoding="utf-8")
                json.dump(result.profile, profile_tmp, ensure_ascii=False, indent=1)
                profile_tmp.close()
                profile_path = profile_tmp.name
        else:
            # 先认底本：图鉴补丁只支持这一份汉化底本（ARM9 镜像指纹一致）
            try:
                image = rom_mod.decode_image(rom_bytes)
            except Exception:
                image = None
            if image is not None:
                fp = rom_mod.arm9_fingerprint(image)
                allowed = getattr(rom_mod, "SUPPORTED_ARM9_SHA256S",
                                  [rom_mod.SUPPORTED_ARM9_SHA256])
                if fp not in allowed:
                    raise GuideIncompatible(
                        "这不是图鉴补丁支持的汉化底本（ARM9 指纹 %s…）。"
                        "常见原因是英文翻译版或其它汉化版本；请改用原汉化底本，"
                        "或勾选「一键兼容」让工具自动适配。" % fp[:16])

        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "in.nds")
            dst = os.path.join(tmp, "out.nds")
            with open(src, "wb") as fp:
                prepared, note = rom_mod.normalize_for_guide(rom_bytes)
                if note:
                    log("  | 底本规整：%s" % note)
                fp.write(prepared)
            data = _run_installer(src, dst, log, profile_path)
    finally:
        if profile_tmp is not None:
            try:
                os.remove(profile_tmp.name)
            except OSError:
                pass

    log("图鉴与调查基础补丁已准备（%d 字节）" % len(data))
    return data


def finish(rom_bytes, log=print):
    """Convert to the release lazy layout after all selected byte patches."""
    from .guide_lazy import install as lazy
    try:
        r7 = guide_r7.prepare(rom_bytes, install_fresh=False)
        if r7 is not None:
            log("  | 图鉴 R7：打包后完整性校验通过")
            return rom_mod.update_capacity(r7)
        data, reclaimed = lazy.build(rom_bytes)
    except (AssertionError, ValueError, IndexError, KeyError, OSError, struct.error) as exc:
        reason = str(exc) or "引擎、资源或封装布局与已验证版本不一致"
        raise GuideIncompatible("按需图鉴转换失败：%s" % reason) from exc
    if reclaimed:
        log("已安装按需图鉴 + 2R 调查框；释放常驻空间 %d 字节。" % reclaimed)
    return rom_mod.update_capacity(data)


def install(rom_bytes, log=print, compat=False):
    """Install the bestiary alone; the shared multi-feature pipeline uses both stages."""
    return finish(prepare(rom_bytes, log, compat), log)
