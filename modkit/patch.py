# -*- coding: utf-8 -*-
"""功能脚本（features/*.json）的加载与应用。

每个功能是一个 JSON：
    {
      "name": "eight_way_axis_collision",
      "label": "八方向移动 + 逐轴碰撞",
      "description": "...",
      "base": 33554432,                 # 0x02000000，镜像基址
      "requires": ["..."],              # 可选：依赖的其它功能
      "runs": [ {"offset": ..., "old": "hex", "new": "hex"}, ... ]
    }

应用规则：
  * offset 是**镜像内绝对地址**（0x02xxxxxx）；
  * old 是"应用前应有的字节"，不匹配就报错（避免打到别的版本上）；
  * 同一个功能可重复应用（幂等：若已是 new，则跳过）。
"""
import json
import os

FEATURE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "features")


class PatchError(Exception):
    pass


def load_features():
    """返回按文件名排序的功能列表（已解析的 dict）。"""
    items = []
    for name in sorted(os.listdir(FEATURE_DIR)):
        if not name.endswith(".json"):
            continue
        with open(os.path.join(FEATURE_DIR, name), encoding="utf-8") as fp:
            data = json.load(fp)
        data.setdefault("id", name[:-5])
        data.setdefault("label", data["id"])
        data.setdefault("description", "")
        data.setdefault("requires", [])
        data.setdefault("kind", "bytes")
        items.append(data)
    items.sort(key=lambda d: (d.get("order", 1000), d["id"]))
    return items


def old_variants(run):
    """返回 run 允许的所有 old 字节。

    old 可以是十六进制字符串（单一底本），也可以是字符串列表（同一补丁的
    多个历史版本 / 不同底本）。第一个值视为规范原版，用于回退。
    """
    raw = run["old"]
    values = [raw] if isinstance(raw, str) else list(raw)
    return [bytes.fromhex(x) for x in values]


def _apply_runs(image, feature):
    base = feature.get("base", 0x02000000)
    changed = 0
    for run in feature["runs"]:
        off = run["offset"] - base
        olds = old_variants(run)
        old = olds[0]
        new = bytes.fromhex(run["new"])
        cur = bytes(image[off:off + len(old)])
        if cur == new:
            continue                      # 已经打过了
        if cur not in olds:
            raise PatchError(
                "%s: 地址 %08X 处字节不匹配\n  期望 %s\n  实际 %s\n（ROM 不是该功能支持的底本，或已被其它补丁改过）"
                % (feature["id"], run["offset"],
                   " / ".join(x.hex() for x in olds), cur.hex()))
        image[off:off + len(new)] = new
        changed += len(new)
    return changed


def _revert_retired(image, feature, selected):
    """Revert blocks occupied by older versions of a feature.

    The first `old` value is the canonical original; the remaining values
    and the feature's own `new` state are old layouts.  They are restored
    before the feature is applied at its current positions.  A feature opts
    in with `reclaim_when_selected` (default: selecting the feature itself).
    """
    blocks = feature.get("retired_runs") or []
    if not blocks:
        return 0
    triggers = feature.get("reclaim_when_selected") or [feature["id"]]
    if not set(triggers).intersection(selected):
        return 0
    base = feature.get("base", 0x02000000)
    reverted = 0
    for block in blocks:
        off = block["offset"] - base
        original, *retired = old_variants(block)
        current = bytes(image[off:off + len(original)])
        if current in retired or current == bytes.fromhex(block["new"]):
            image[off:off + len(original)] = original
            reverted += len(original)
    return reverted


def bundles_of(features, selected):
    """返回选中项里需要"内置补丁包"的功能 id 列表。"""
    by_id = {f["id"]: f for f in features}
    out = []
    for fid in selected:
        f = by_id.get(fid)
        if f is not None and f.get("kind") == "bundle" and f.get("bundle") not in out:
            out.append(f["bundle"])
    return out


def install_pipeline(rom_bytes, features, selected, log=print, compat=False):
    """从一份 ROM 出发安装选中功能，返回 (新 ROM, 统计列表)。

    GUI 的正常安装与「复原」从备份重建共用同一条流水线，保证两次的
    字节结果一致。selected 里可以包含 bundle（图鉴）和 option（一键兼容）。
    """
    from . import guide as guide_mod
    from . import guide_r7
    from . import rom as rom_mod

    base = bytearray(rom_bytes)
    has_guide = "guide" in bundles_of(features, selected)
    if has_guide:
        base = guide_mod.prepare(base, log, compat=compat)
    image = rom_mod.decode_image(base)
    image, done = apply_features(image, features, selected)
    try:
        out = guide_r7.rebuild_if_installed(base, image)
    except (ValueError, IndexError, KeyError, OSError) as exc:
        raise guide_mod.GuideIncompatible(str(exc)) from exc
    if out is None:
        out, _info = rom_mod.rebuild_rom(base, image)
    if has_guide:
        out = guide_mod.finish(out, log)
    return rom_mod.update_capacity(out), done


def apply_features(image, features, selected):
    """在镜像副本上依序应用选中的功能，返回 (新镜像, 统计列表)。"""
    by_id = {f["id"]: f for f in features}
    done = []
    done_by_id = {}
    image = bytearray(image)

    def run(fid, stack):
        if fid in done_ids:
            return done_by_id[fid]
        if fid in stack:
            raise PatchError("功能依赖成环：%s" % " -> ".join(stack + [fid]))
        if fid not in by_id:
            raise PatchError("未知功能：%s" % fid)
        feature = by_id[fid]
        for dep in feature["requires"]:
            run(dep, stack + [fid])
        n = _apply_runs(image, feature)
        done_ids.add(fid)
        entry = {"id": fid, "label": feature["label"], "bytes": n}
        done.append(entry)
        done_by_id[fid] = entry
        return entry

    done_ids = set()
    # Features that declare retired layouts opt in through data, so this
    # loop knows nothing about any particular feature id.
    for feature in features:
        reverted = _revert_retired(image, feature, selected)
        if reverted:
            entry = run(feature["id"], [])
            entry["bytes"] += reverted
    for fid in selected:
        feature = by_id.get(fid)
        if feature is not None and feature.get("kind") == "bundle":
            # 由内置第三方补丁包提供，字节层不需要额外操作
            if fid not in done_ids:
                done_ids.add(fid)
                done.append({"id": fid, "label": feature["label"], "bytes": 0, "bundle": True})
            continue
        run(fid, [])
    return image, done
