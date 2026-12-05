# -*- coding: utf-8 -*-
"""一键兼容：把第三方图鉴补丁「不认」的底本，转成它能认的形态。

═══ 为什么需要它 ═══
第三方 profile（vendor/mm3_guide/profile_manifest.json）用**精确 SHA256**
判定底本身份。凡是改动过资源字节的 ROM 都会被判成「不兼容」，哪怕这些改动
与图鉴功能毫无关系。

═══ 兼容化的三条路径 ═══
1. 容器归一：容量 / 卡带ID / ARM9 入口地址 / 头部 CRC16 / RSA 块指针。
2. 引擎还原：把主段逆向还原回基准 —— **用归一化哈希反推**该还原哪几项，
   不盲目回退（例如「八方向移动」本来就是底本自带的，回退它反而会破坏基准）。
3. 资源适配：把「精确哈希」降级为「结构等价」—— 字体几何与字位空闲、
   文本表行数、模型成员齐全即可。引擎层校验保持严格。

另外，已装图鉴的 ROM 走「刷新驻留段」：直接把驻留段换成带显示修复的版本
（不需要重新安装，不动任何资源）。

═══ 边界 ═══
图鉴 resident 内部是**写死地址的引擎调用**，所以引擎层（ARM9 钩子、主段
归一化哈希、ITCM/DTCM/Overlay）必须一致。引擎不同的 ROM 无法自动兼容，
会明确报出卡在哪一项，不会瞎改。
"""
import hashlib
import json
import os
import struct
import sys

from . import patch as patch_mod
from . import rom as rom_mod

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENDOR_DIR = os.path.join(ROOT, "vendor", "mm3_guide")
PROFILE_PATH = os.path.join(VENDOR_DIR, "profile_manifest.json")
ASSET_DIR = os.path.join(VENDOR_DIR, "assets")

# resident815.bin 的文件头签名（显示修复不会碰这 16 字节）
RESIDENT_SIG = bytes.fromhex("f0b581b004461c4dee6a1c4fe0193146")


class CompatError(Exception):
    """无法自动兼容 —— 必须让用户知道卡在哪一项。"""


class CompatResult(object):
    def __init__(self, rom, profile=None, needs_install=True, actions=None):
        self.rom = rom                # 兼容化后的 ROM 字节
        self.profile = profile        # 派生 profile（dict）；None = 用官方 profile
        self.needs_install = needs_install   # 是否还需要调用第三方安装器
        self.actions = actions or []  # 人类可读的动作清单


# ----------------------------------------------------------------- 基础工具

def _vendor_path():
    for path in (VENDOR_DIR, os.path.join(VENDOR_DIR, "vendor")):
        if path not in sys.path:
            sys.path.insert(0, path)


def _vendor_modules():
    """返回 (ndspy.rom, portable_resources)。"""
    _vendor_path()
    import ndspy.rom
    import portable_resources as resources
    return ndspy.rom, resources


def load_profile():
    with open(PROFILE_PATH, encoding="utf-8-sig") as fp:
        return json.load(fp)


def hotfixed_resident():
    """取带显示修复的 resident815.bin（与安装器内存修复同源）。

    安装器在读 profile 时就会把磁盘上的 resident815.bin 换成打过显示修复的
    版本，这里必须调用**同一个**函数，否则刷新出来的驻留段与安装路径不一致。
    """
    _vendor_path()
    import install_mm3_patch as installer
    with open(os.path.join(ASSET_DIR, "resident815.bin"), "rb") as fp:
        return installer.patch_catalog_display(fp.read())


def _sha(data):
    return hashlib.sha256(bytes(data)).hexdigest()


def _crc16(data):
    _vendor_path()
    from ndspy._common import crc16
    return crc16(bytes(data))


# ------------------------------------------------------------ 1. 容器归一

def _normalize_container(data, profile, log):
    """容量 / 卡带ID / ARM9 入口地址 / 头部 CRC16 / RSA 指针的归一。"""
    notes = []
    data = bytearray(data)

    # 容量：小于 64MiB 的补齐（沿用工具箱原有逻辑）；其它尺寸在派生 profile 里放宽
    if len(data) < 0x4000000:
        old = len(data)
        data += bytes([0xFF]) * (0x4000000 - old)
        notes.append("容量补齐到 64MiB（%d → %d 字节）" % (old, len(data)))

    # 卡带ID（profile 要求 BM9J）
    want = profile.get("game_code", "").encode("ascii")
    if want and bytes(data[0x0C:0x10]) != want:
        notes.append("卡带ID 由 %s 改为 %s" %
                     (bytes(data[0x0C:0x10]).decode("latin1"), want.decode("ascii")))
        data[0x0C:0x10] = want

    # ARM9 入口地址 / RAM 地址（纯元数据，可安全修正）
    for at, expect, label in ((0x24, 0x02000800, "ARM9入口地址"),
                              (0x28, 0x02000000, "ARM9 RAM地址")):
        cur = struct.unpack_from("<I", data, at)[0]
        if cur != expect:
            notes.append("%s 由 0x%08X 改为 0x%08X" % (label, cur, expect))
            struct.pack_into("<I", data, at, expect)

    # RSA 块：指针非法时归零（安装器支持无 RSA 块）
    rsa = struct.unpack_from("<I", data, 0x1000)[0]
    if rsa and not (0x4000 <= rsa and rsa + 0x88 <= len(data)):
        notes.append("RSA 块指针 0x%X 越界，已归零" % rsa)
        struct.pack_into("<I", data, 0x1000, 0)

    # 头部 CRC16（覆盖 0x000-0x15D）
    struct.pack_into("<H", data, 0x15E, _crc16(data[:0x15E]))
    return bytes(data), notes


# ---------------------------------------------------------- 2. 已装图鉴检测

def _hook_state(main, profile):
    """返回 (before 态命中数, after 态命中数)。"""
    before = after = 0
    for row in profile["hooks"]:
        at = row["address"] - main.ramAddress
        for key, counter in (("before", "b"), ("after", "a")):
            blob = bytes.fromhex(row[key])
            if bytes(main.data[at:at + len(blob)]) == blob:
                if counter == "b":
                    before += 1
                else:
                    after += 1
    return before, after


def detect_installed(data, profile):
    """判断这份 ROM 是否已经装了本套图鉴补丁。

    返回 dict：{installed, reason, rom, code}
    """
    ndspy_rom, _res = _vendor_modules()
    rom = ndspy_rom.NintendoDSRom(bytes(data))
    code = rom.loadArm9()
    engine = profile["engine"]
    out = {"installed": False, "reason": "", "rom": rom, "code": code}

    if len(code.sections) < 4:
        out["reason"] = "ARM9 只有 %d 段，未安装图鉴驻留段" % len(code.sections)
        return out
    resident = code.sections[3]
    if resident.ramAddress != engine["resident_address"] or len(resident.data) != engine["resident_bytes"]:
        out["reason"] = "ARM9 第 4 段不是图鉴驻留段（ram=0x%08X len=%d）" % (
            resident.ramAddress, len(resident.data))
        return out

    before, after = _hook_state(code.sections[0], profile)
    if after != len(profile["hooks"]) or before:
        out["reason"] = ("图鉴只装了一半（钩子 before 态 %d / after 态 %d，"
                         "应为 0 / %d）" % (before, after, len(profile["hooks"])))
        return out

    # 资源侧也要确认已就位，否则属于部分安装
    files = {rom.filenames.filenameOf(i): rom.files[i]
             for i in range(len(rom.files)) if rom.filenames.filenameOf(i)}
    _ndspy, resources = _vendor_modules()
    font = files.get("LC12.NFTR")
    if font:
        cmap = resources.nftr_map(font)
        with open(os.path.join(ASSET_DIR, "ui_glyphs.json"), encoding="utf8") as fp:
            codes = [int(c) for c in json.load(fp)]
        occupied = [c for c in codes if cmap.get(c, 65535) != 65535]
        if len(occupied) != len(codes):
            out["reason"] = ("图鉴只装了一半（字体 PUA 字位只占用 %d/%d）"
                             % (len(occupied), len(codes)))
            return out
    menu = files.get("Menu/pack_data.pak")
    if menu:
        members = resources.pak_members(menu)
        missing = [n for n in profile["new_menu_members"] if n not in members]
        if missing:
            out["reason"] = "图鉴只装了一半（菜单包缺 %s）" % missing[:3]
            return out

    out["installed"] = True
    out["reason"] = "已安装图鉴"
    return out


# -------------------------------------------------------- 3. 驻留段刷新

def refresh_resident(data, profile, log):
    """把已安装图鉴的 ROM 里的驻留段，换成带显示修复的新版本。"""
    image = rom_mod.decode_image(data)
    resident = hotfixed_resident()
    off = image.find(RESIDENT_SIG)
    if off < 0:
        raise CompatError("在 ARM9 镜像里找不到图鉴驻留段，无法刷新。")
    if off + len(resident) > len(image):
        raise CompatError("ARM9 镜像里的驻留段长度不足，无法刷新。")
    old = bytes(image[off:off + len(resident)])
    if old == resident:
        return data, "驻留段已经是最新版本（显示修复已就位），未改动。"
    new_image = image[:off] + resident + image[off + len(resident):]
    out, _info = rom_mod.rebuild_rom(data, new_image)
    back = rom_mod.decode_image(out)
    if bytes(back[off:off + len(resident)]) != resident:
        raise CompatError("驻留段刷新后回读校验失败，已放弃写出。")
    return out, "图鉴驻留段已刷新为最新版本（含显示修复，%d 字节）" % len(resident)


# ------------------------------------------------------- 4. 引擎层还原

def _normalized_main_hash(image, profile):
    """主段按 profile 的容差区间归一化后的 SHA256（与第三方安装器同一算法）。"""
    engine = profile["engine"]
    norm = bytearray(image[:engine["main_bytes"]])
    for at, n in engine["main_normalize_spans"]:
        norm[at:at + n] = bytes(n)
    return _sha(norm)


def _revert_subset(image, features):
    """把指定功能集合的补丁逆向还原，返回 (新镜像, 还原说明)。"""
    out = bytearray(image)
    reverted = []
    for feature in features:
        base = feature.get("base", 0x02000000)
        hits = 0
        for run in feature.get("runs", []):
            off = run["offset"] - base
            old = patch_mod.old_variants(run)[0]
            new = bytes.fromhex(run["new"])
            if off < 0 or off + len(new) > len(out):
                continue
            if bytes(out[off:off + len(new)]) == new:
                out[off:off + len(old)] = old
                hits += 1
        if hits:
            reverted.append("%s（%d 处）" % (feature["label"], hits))
    return bytes(out), reverted


def restore_canonical_engine(image, profile):
    """把 ARM9 主段还原成图鉴补丁要求的基准。

    注意：**不能**盲目回退本工具箱的功能 —— 「八方向移动 + 逐轴碰撞」是
    底本自带的（profile 的基准哈希就是带它的版本），回退它反而会破坏基准。
    所以这里用归一化哈希反推：枚举功能子集，找出能把主段哈希恢复到
    profile 基准的那一组。

    返回 (新镜像, 还原说明, 说明文字)。无法还原时抛 CompatError。
    """
    engine = profile["engine"]
    target = engine["normalized_main_sha256"]
    if _normalized_main_hash(image, profile) in target:
        return image, [], "主段已与图鉴补丁基准一致（无需回退）"

    candidates = [f for f in patch_mod.load_features() if f.get("kind") == "bytes"]
    for mask in range(1, 1 << len(candidates)):
        subset = [candidates[i] for i in range(len(candidates)) if mask >> i & 1]
        trial, reverted = _revert_subset(image, subset)
        if not reverted:
            continue
        if _normalized_main_hash(trial, profile) in target:
            return trial, reverted, "已回退：%s" % "、".join(reverted)

    detected = []
    for feature in candidates:
        base = feature.get("base", 0x02000000)
        for run in feature.get("runs", []):
            off = run["offset"] - base
            new = bytes.fromhex(run["new"])
            if off < 0 or off + len(new) > len(image):
                continue
            if bytes(image[off:off + len(new)]) == new:
                detected.append(feature["label"])
                break
    raise CompatError(
        "ARM9 主段与图鉴补丁的基准不一致，且无法自动还原"
        "（可能相关的功能：%s）。图鉴补丁要求引擎与基准完全一致，"
        "请改用未打补丁的原始底本。"
        % ("、".join(sorted(set(detected))) or "未知来源"))


# -------------------------------------------------- 4b. 新底本变体注册

def register_base_variant(data, profile, log):
    """把「引擎布局一致、但主段/ITCM 被第三方 mod 改过」的底本注册为新变体。

    与 restore_canonical_engine 的区别：那里是把主段**回滚**到已知基准；
    这里是不改一个字节，只把当前底本的指纹**加入允许列表** —— 用于用户
    刻意保留的第三方改动（如地图 BGM / 战斗 BGM mod），回滚会破坏这些功能。

    注册前提（缺一不可，保证图鉴 resident 的写死地址调用仍然成立）：
      · ARM9 三段布局、入口、codeSettings、DTCM、Overlay 表与基准一致；
      · 16 个图鉴钩子全部处于 before 态（未装过图鉴/无部分补丁）；
      · arena_main 指针处于 before 态；
      · ITCM 的移动站点（arena_itcm + sites）与某个已知变体一致，
        或 ITCM 长度不同而站点一致（新 BGM 代码塞进 ITCM 的情况）；
      · ITCM 长度不超过 Help 模块起点，不会覆盖图鉴帮助代码。

    返回 (engine_overrides, 说明文字)。不满足前提时抛 CompatError。
    """
    _ndspy, _res = _vendor_modules()
    rom = _ndspy.NintendoDSRom(bytes(data))
    try:
        code = rom.loadArm9()
    except Exception:
        raise CompatError("ARM9 无法解码，不能注册新底本变体。")
    e = profile["engine"]
    if len(code.sections) != 3:
        raise CompatError("ARM9 段数不是 3，疑似已装图鉴，不能注册新底本变体。")
    main, itcm, dtcm = code.sections

    def require(cond, msg):
        if not cond:
            raise CompatError(msg)

    require((main.ramAddress, len(main.data), main.bssSize)
            == (e["main_address"], e["main_bytes"], 0),
            "ARM9 主段布局与图鉴基准不同，不能自动适配。")
    require(code.codeSettingsOffs == e["code_settings_offset"],
            "SDK 设置位置与图鉴基准不同。")
    require((itcm.ramAddress, itcm.bssSize) == (e["itcm_address"], 0),
            "ITCM 地址或 BSS 与图鉴基准不同。")
    dtcm_sha = _sha(dtcm.data)
    dtcm_ok = ((dtcm.ramAddress, len(dtcm.data), dtcm.bssSize)
               == (e["dtcm_address"], e["dtcm_bytes"], e["dtcm_BSS"]))
    dtcm_ok = dtcm_ok and (dtcm_sha in e["dtcm_sha256"]
                           if isinstance(e["dtcm_sha256"], list)
                           else dtcm_sha == e["dtcm_sha256"])
    require(dtcm_ok, "DTCM 与图鉴基准不同。")
    require(_sha(rom.arm9OverlayTable) in e["overlay_table_sha256"]
            if isinstance(e["overlay_table_sha256"], list)
            else _sha(rom.arm9OverlayTable) == e["overlay_table_sha256"],
            "Overlay 表与图鉴基准不同。")
    overlays = rom.loadArm9Overlays()
    require(bool(overlays) and
            max(o.ramAddress + o.ramSize + o.bssSize for o in overlays.values())
            == e["resident_address"],
            "Overlay 末端与图鉴驻留地址不同。")
    arena_main = struct.unpack_from(
        "<I", main.data, e["arena_main_address"] - main.ramAddress)[0]
    require(arena_main == e["arena_main_before"],
            "主 Arena 指针已被其它补丁占用，不能注册新底本。")
    bad = []
    for row in profile["hooks"]:
        at = row["address"] - main.ramAddress
        old = bytes.fromhex(row["before"])
        if bytes(main.data[at:at + len(old)]) != old:
            bad.append("%08X" % row["address"])
    require(not bad, "以下图鉴钩子已被改动/部分安装，不能注册新底本：%s" % bad[:5])

    # ITCM 移动站点：必须匹配某个已知变体的 arena + sites
    arena_itcm = struct.unpack_from(
        "<I", main.data, e["arena_itcm_address"] - main.ramAddress)[0]
    base_variant = None
    for v in e["movement_variants"]:
        if arena_itcm != v["arena_itcm_before"]:
            continue
        if all(bytes(main.data[int(a) - main.ramAddress:
                               int(a) - main.ramAddress + 4]).hex() == blob
               for a, blob in v["sites"].items()):
            base_variant = v
            break
    require(base_variant is not None,
            "ITCM 移动站点不属于任何已知变体（arena=0x%08X），不能自动适配。"
            % arena_itcm)

    tail_at = e["help_itcm_address"] - itcm.ramAddress
    require(len(itcm.data) <= tail_at,
            "ITCM 长度 %d 超过 Help 模块起点 %d，会覆盖图鉴帮助代码。"
            % (len(itcm.data), tail_at))

    engine = json.loads(json.dumps(e))
    notes = []

    # 主段：保留 mod 字节，只把归一化哈希加入允许列表
    norm = bytearray(main.data)
    for at, n in e["main_normalize_spans"]:
        norm[at:at + n] = bytes(n)
    nh = _sha(norm)
    allowed = list(e["normalized_main_sha256"])
    if nh not in allowed:
        allowed.append(nh)
        engine["normalized_main_sha256"] = allowed
        notes.append("主段以当前字节为准（新增归一化哈希 %s…）" % nh[:12])

    # ITCM：长度不同则注册新变体，自带 itcm_sha256（安装器已支持）
    if len(itcm.data) not in {v["itcm_bytes"] for v in e["movement_variants"]}:
        v = json.loads(json.dumps(base_variant))
        v["id"] = "base_variant_%d" % len(itcm.data)
        v["itcm_bytes"] = len(itcm.data)
        v["itcm_sha256"] = _sha(itcm.data)
        v["note"] = "第三方 mod 的 ITCM（保留原移动站点）"
        engine["movement_variants"] = list(e["movement_variants"]) + [v]
        notes.append("ITCM 新变体 %d 字节（sha %s…）已注册"
                     % (len(itcm.data), v["itcm_sha256"][:12]))
    elif _sha(itcm.data) not in (e["original_itcm_sha256"], e["diagonal_itcm_sha256"]):
        # 长度撞上已知变体但内容不同：给该变体补 itcm_sha256
        variants = json.loads(json.dumps(e["movement_variants"]))
        for v in variants:
            if v["itcm_bytes"] == len(itcm.data):
                v["itcm_sha256"] = _sha(itcm.data)
        engine["movement_variants"] = variants
        notes.append("ITCM 内容哈希已更新为 %s…" % _sha(itcm.data)[:12])

    require(notes, "底本与基准一致，无需注册新变体。")
    return engine, "；".join(notes)


# ------------------------------------------------------- 5. 结构等价校验

def _check_structure(rom, profile, log):
    """把「精确哈希」换成「结构等价」：字体几何、文本表行数、模型成员。

    返回 (是否通过, 说明列表, 失败原因)
    """
    _ndspy, resources = _vendor_modules()
    problems = []
    notes = []
    files = {rom.filenames.filenameOf(i): rom.files[i]
             for i in range(len(rom.files)) if rom.filenames.filenameOf(i)}

    # 5.1 关键文件必须在
    for path in list(profile["required_files"]) + ["pack_data.pak", "Menu/pack_data.pak"]:
        if path not in files:
            problems.append("缺少文件：%s" % path)
    if problems:
        return False, notes, "；".join(problems)

    # 5.2 字体：格式、字形几何、PUA 字位空闲
    with open(os.path.join(ASSET_DIR, "ui_glyphs.json"), encoding="utf8") as fp:
        glyphs = json.load(fp)
    codes = sorted(int(c) for c in glyphs)
    donor_cell = len(bytes.fromhex(list(glyphs.values())[0]["cell"]))
    font = files["LC12.NFTR"]
    if font[:4] != b"RTFN":
        problems.append("字体 LC12.NFTR 不是 NFTR 格式")
    else:
        info = resources.nftr_info(font)
        if info["stride"] != donor_cell:
            problems.append("字体字格宽度不符（目标 %d 字节，补丁需要 %d 字节）"
                            % (info["stride"], donor_cell))
        cmap = resources.nftr_map(font)
        busy = [c for c in codes if cmap.get(c, 65535) != 65535]
        if busy:
            problems.append("字体 PUA 字位 0x%X-0x%X 已被占用" %
                            (min(busy), max(busy)))
        if info["count"] + len(codes) > 65535:
            problems.append("字体字形数量过多")
        else:
            notes.append("字体：NFTR 格式、字格 %d 字节、%d 个字形，PUA 字位空闲"
                         % (info["stride"], info["count"]))

    # 5.3 调色板
    palette = files["FontColor.NCLR"]
    if palette[:4] not in (b"NCLR", b"RLCN") or len(palette) < 8:
        problems.append("调色板 FontColor.NCLR 格式不可用")
    else:
        notes.append("调色板：NCLR 格式可用")

    # 5.4 文本表：行数必须与引擎写死的表长一致
    layout = (("xls/data/pack_data.pak", "ENE_MONSTER.ARR", 515 * 108),
              ("xls/data/pack_data.pak", "ITEMLIST.ARR", 1607 * 12),
              ("xls/data/pack_data.pak", "MAP_INFO.ARR", 363 * 20))
    for pak, member, size in layout:
        members = resources.pak_members(files[pak])
        blob = members.get(member)
        if blob is None:
            problems.append("%s 缺成员 %s" % (pak, member))
        elif len(blob) != size:
            problems.append("%s/%s 长度 %d，引擎要求 %d" % (pak, member, len(blob), size))
    for pak, member in (("xls/data/pack_data.pak", "ENE_MONSTER.NAM"),
                        ("xls/data/pack_data.pak", "ITEMLIST.NAM"),
                        ("xls/data/pack_data.pak", "SKILL_TABLE.NAM"),
                        ("xls/data/pack_data.pak", "MAP_INFOW.NAM"),
                        ("xls/pack_data.pak", "SETUMEI_ITEM.SET"),
                        ("xls/pack_data.pak", "SETUMEI_TOKUGI.SET"),
                        ("xls/pack_data.pak", "SETUMEI_SUBABILITY.SET")):
        members = resources.pak_members(files[pak])
        if member not in members:
            problems.append("%s 缺成员 %s" % (pak, member))
    if not problems:
        notes.append("文本表：怪物 515 / 道具 1607 / 地图 363 行，名称与说明表齐全")

    # 5.5 模型：所需模型必须齐全（允许有额外模型）
    for pak, required in profile["required_models"].items():
        members = resources.pak_members(files[pak])
        have = {n for n in members if n.endswith(".MOG")}
        missing = sorted(set(required) - have)
        if missing:
            problems.append("%s 缺模型 %d 个（%s…）" % (pak, len(missing), missing[:3]))
        else:
            notes.append("模型：%s 的 %d 个模型齐全" % (pak, len(required)))

    return (not problems), notes, "；".join(problems)


# ------------------------------------------------------- 6. 派生 profile

def derive_profile(profile, data, notes):
    """生成放宽了资源身份校验的派生 profile（引擎层保持严格）。"""
    derived = json.loads(json.dumps(profile))
    derived["derived_by"] = "MM3 ModKit 一键兼容"
    derived["relaxed_checks"] = [
        "required_files: 精确 SHA256 → 结构等价（字体几何 / 文本表行数 / 成员齐全）",
        "required_pak_members: 精确 SHA256 → 成员存在性",
        "required_models: 精确 SHA256 + 成员集合全等 → 所需模型齐全（允许额外模型）",
    ]
    derived["required_files"] = {}
    derived["required_pak_members"] = {}
    derived["required_models"] = {}

    capacity = len(data)
    allowed = list(profile.get("allowed_ROM_capacities") or [profile["ROM_capacity"]])
    if capacity not in allowed:
        allowed.append(capacity)
        derived["allowed_ROM_capacities"] = allowed
        notes.append("ROM 容量 %d 字节加入允许列表" % capacity)

    # NitroFS：文件数与底本不同时放宽为「必需文件齐全即可」
    ndspy_rom, _res = _vendor_modules()
    try:
        rom = ndspy_rom.NintendoDSRom(bytes(data))
        count = len(rom.files)
    except Exception:
        count = None
    if count is not None:
        counts = list(profile.get("allowed_NitroFS_counts")
                      or [profile.get("NitroFS_files")])
        if count not in counts:
            counts.append(count)
            derived["allowed_NitroFS_counts"] = counts
            derived["strict_filenames"] = False
            notes.append("NitroFS 文件数 %d 加入允许列表（必需文件须齐全）" % count)
    return derived


# ================================================================ 主流程

def compatify(rom_bytes, log=print):
    """把 ROM 兼容化。返回 CompatResult。"""
    profile = load_profile()
    actions = []

    # ---- 1. 容器归一 -------------------------------------------------
    data, notes = _normalize_container(rom_bytes, profile, log)
    for note in notes:
        actions.append("容器归一：" + note)

    # ---- 2. 已装图鉴？→ 刷新驻留段 ------------------------------------
    state = detect_installed(data, profile)
    if state["installed"]:
        from .guide_lazy.install import legacy_catalog_matches
        if not legacy_catalog_matches(state["code"].sections[3]):
            raise CompatError("已装旧图鉴含不同的图鉴资料布局，未覆盖；请使用受支持的原始中文底本。")
        try:
            data, note = refresh_resident(data, profile, log)
        except CompatError as exc:
            raise CompatError("刷新已安装的图鉴失败：%s" % exc)
        actions.append(note)
        return CompatResult(data, None, needs_install=False, actions=actions)

    # ---- 3. 未装图鉴：把主段还原成图鉴补丁要求的基准 ------------------
    try:
        image = rom_mod.decode_image(data)
    except Exception:
        image = None
    engine_overrides = None
    if image is not None:
        try:
            image, reverted, note = restore_canonical_engine(image, profile)
            if reverted:
                try:
                    data, _info = rom_mod.rebuild_rom(data, image)
                except SystemExit as exc:
                    raise CompatError("回退工具箱功能时重打包失败：%s" % exc)
                actions.append("引擎还原：" + note)
            elif note:
                actions.append("引擎校验：" + note)
        except CompatError as exc:
            # 主段无法回滚到基准：尝试「底本变体注册」——保留第三方 mod 字节，
            # 只把当前指纹加入派生 profile 的允许列表（如地图/战斗 BGM mod）。
            engine_overrides, note = register_base_variant(data, profile, log)
            actions.append("底本兼容：" + note)

    # ---- 4. 结构等价校验 → 派生 profile -------------------------------
    ndspy_rom, _res = _vendor_modules()
    rom = ndspy_rom.NintendoDSRom(bytes(data))
    ok, notes, why = _check_structure(rom, profile, log)
    if not ok:
        raise CompatError("这份 ROM 与图鉴补丁的结构差异过大，无法自动兼容：%s" % why)
    for note in notes:
        actions.append("结构校验：" + note)

    derived = derive_profile(profile, data, actions)
    if engine_overrides:
        derived["engine"] = engine_overrides
        derived["relaxed_checks"].append(
            "engine: 新底本变体注册（保留第三方 mod，只扩展主段/ITCM 指纹允许列表）")
    actions.append("已生成派生 profile：资源身份校验降级为结构等价，引擎层按当前底本指纹校验")
    return CompatResult(data, derived, needs_install=True, actions=actions)
