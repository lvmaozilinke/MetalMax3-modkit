# -*- coding: utf-8 -*-
"""复原（撤销）功能：把 ROM 恢复到未安装某个补丁前的状态。

两条路径：

1. 有备份（正常安装时自动生成）—— 从保存的原始 ROM 出发，跳过要复原的
   功能重新安装。这是唯一能精确复原「图鉴 + 2R 调查框」的办法，因为该
   第三方补丁会重排整个 ROM 的文件布局、追加 ARM9 驻留段并改写 NitroFS，
   无法靠交换几个字节可逆。

2. 无备份 —— 明确拒绝。因为部分底本（如「初稿」）本身已带八方向补丁，
   单看 new 字节无法区分「底本自带」和「工具装上去的」，盲目逆向会误伤
   底本。必须使用安装时自动保存的备份才能精确复原。

备份放在输出 ROM 同目录的隐藏式文件夹「.<文件名>.mm3restore」里：
    original.nds   打补丁前的完整 ROM
    record.json    输入/输出 SHA256、功能清单、是否用过一键兼容
工具箱根目录另有 restore_index.json 索引，ROM 复制到模拟器目录后仍能凭
字节 SHA256 找到备份。
"""
import hashlib
import json
import os
import time

from . import patch as patch_mod
from . import rom as rom_mod

INDEX_NAME = "restore_index.json"
BACKUP_SUFFIX = ".mm3restore"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX_PATH = os.path.join(ROOT, INDEX_NAME)


def sha(data):
    return hashlib.sha256(bytes(data)).hexdigest()


def _load_index():
    try:
        with open(INDEX_PATH, encoding="utf-8") as fp:
            data = json.load(fp)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_index(index):
    tmp = INDEX_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fp:
        json.dump(index, fp, ensure_ascii=False, indent=1)
    os.replace(tmp, INDEX_PATH)


def backup_dir_for(out_path):
    folder = os.path.dirname(os.path.abspath(out_path)) or os.curdir
    stem = os.path.splitext(os.path.basename(out_path))[0]
    return os.path.join(folder, "." + stem + BACKUP_SUFFIX)


def _record_path(folder, out_digest):
    return os.path.join(folder, "records", out_digest + ".json")


def save_backup(src_path, src_bytes, out_path, selected, compat, out_bytes, log):
    """在一次成功安装后保存原始 ROM 与功能记录。

    按「输入 SHA / 输出 SHA」分目录存放：同一输出路径反复打不同组合的补丁，
    或换用别的底本时，旧记录都不会被覆盖。
    """
    in_digest = sha(src_bytes)
    out_digest = sha(out_bytes)
    if in_digest == out_digest:
        log("ROM 字节未变化，未新建复原记录。")
        return None
    folder = os.path.join(backup_dir_for(out_path), in_digest[:16])
    record = {
        "schema": 1,
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "input_path": os.path.abspath(src_path),
        "input_sha256": in_digest,
        "output_path": os.path.abspath(out_path),
        "output_sha256": out_digest,
        "features": list(selected),
        "compat": bool(compat),
    }
    try:
        os.makedirs(os.path.join(folder, "records"), exist_ok=True)
        original = os.path.join(folder, "original.nds")
        if not os.path.isfile(original):
            with open(original, "wb") as fp:
                fp.write(src_bytes)
        with open(_record_path(folder, out_digest), "w", encoding="utf-8") as fp:
            json.dump(record, fp, ensure_ascii=False, indent=1)
    except OSError as exc:
        log("警告：无法保存复原备份（%s）；本次无法使用复原功能。" % exc)
        return None

    index = _load_index()
    index[out_digest] = {"folder": os.path.abspath(folder),
                         "record": os.path.abspath(_record_path(folder, out_digest))}
    try:
        _save_index(index)
    except OSError as exc:
        log("警告：备份索引写入失败（%s），但备份文件本身已保存。" % exc)
    log("已保存复原备份：%s" % folder)
    return record


def _load_backup(folder, record_file):
    """从备份目录读入 (record, original_bytes)，失败返回 (None, None)。"""
    try:
        with open(record_file, encoding="utf-8") as fp:
            record = json.load(fp)
        with open(os.path.join(folder, "original.nds"), "rb") as fp:
            return record, fp.read()
    except (OSError, ValueError):
        return None, None


def find_backup(rom_bytes, rom_path):
    """按 ROM 字节 SHA256 查备份；返回 (record, original_bytes)。"""
    digest = sha(rom_bytes)
    index = _load_index()
    hit = index.get(digest)
    if isinstance(hit, dict) and hit.get("folder"):
        rec = hit.get("record") or os.path.join(hit["folder"], "record.json")
        found = _load_backup(hit["folder"], rec)
        if found[0] is not None:
            return found

    # 索引丢失时，扫描 ROM 同目录（或输出目录）的备份文件夹
    root = backup_dir_for(rom_path)
    candidates = []
    try:
        for name in os.listdir(root):
            folder = os.path.join(root, name)
            if os.path.isdir(folder):
                candidates.append(folder)
    except OSError:
        pass
    candidates.append(root)  # 兼容旧版单文件备份结构
    for folder in candidates:
        records_dir = os.path.join(folder, "records")
        choices = []
        try:
            choices += [os.path.join(records_dir, n) for n in os.listdir(records_dir)
                        if n.endswith(".json")]
        except OSError:
            pass
        choices += [os.path.join(folder, "record.json")]
        for rec in choices:
            found = _load_backup(folder, rec)
            if found[0] is not None and found[0].get("output_sha256") == digest:
                return found
    return None, None


def dependents_of(features, fid):
    """返回直接/间接依赖 fid 的功能 id 集合（复原时必须一起排除）。"""
    by_id = {f["id"]: f for f in features}
    out = set()
    changed = True
    while changed:
        changed = False
        for key, f in by_id.items():
            if key in out:
                continue
            requires = set(f.get("requires", []))
            if fid in requires or requires & out:
                out.add(key)
                changed = True
    return out


def revert_in_image(image, features, fids, log):
    """把指定功能的补丁字节按 new→old 回退（仅内部自检使用）。"""
    by_id = {f["id"]: f for f in features}
    out = bytearray(image)
    done = []
    ordered = sorted(fids, key=lambda x: -len(dependents_of(features, x)))
    for fid in ordered:
        f = by_id.get(fid)
        if f is None or f.get("kind") == "bundle":
            continue
        base = f.get("base", 0x02000000)
        hits = 0
        for run in f.get("runs", []):
            off = run["offset"] - base
            old = patch_mod.old_variants(run)[0]
            new = bytes.fromhex(run["new"])
            if off < 0 or off + len(new) > len(out):
                continue
            if bytes(out[off:off + len(new)]) == new:
                out[off:off + len(old)] = old
                hits += 1
        if hits:
            done.append("%s（%d 处）" % (f.get("label", fid), hits))
        else:
            log("提示：%s 未发现已应用的补丁字节（可能已复原或底本不同）" % f.get("label", fid))
    return bytes(out), done


def restore(rom_bytes, rom_path, fid, features, log=print):
    """复原一个功能；fid=None 表示全部复原。

    返回 (新 ROM bytes, 说明列表)。抛 PatchError 表示无法安全复原。
    """
    record, original = find_backup(rom_bytes, rom_path)
    installed = list(record.get("features", [])) if record else []

    if fid is None:
        exclude = set(installed)
    else:
        exclude = {fid}
        exclude |= dependents_of(features, fid) & set(installed)

    if record is not None and original is not None:
        if fid is not None and not (exclude & set(installed)):
            raise patch_mod.PatchError("复原备份未记录此功能的安装。")
        keep = [x for x in installed if x not in exclude]
        log("找到原始备份，从备份重新构建（保留：%s）" % ("、".join(keep) if keep else "无"))
        out, _done = patch_mod.install_pipeline(
            original, features, keep, log, compat=bool(record.get("compat")))
        # 若保留的功能本来就在底本里（例如初稿自带八方向），重建后的逻辑
        # 镜像与原始完全相同。此时直接返回原始字节，避免重新压缩带来无意义的
        # 物理差异，让「全部复原」严格等于打补丁前的原文件。
        try:
            if bytes(rom_mod.decode_image(out)) == bytes(rom_mod.decode_image(original)):
                out = bytes(original)
        except Exception:
            pass
        if out == rom_bytes:
            raise patch_mod.PatchError(
                "复原后 ROM 与输入完全相同。备份中已含对应补丁，无法用这份备份移除。")
        notes = ["已复原：%s" % (fid if fid is not None else "全部功能")]
        if fid is not None:
            dropped = [x for x in installed if x in exclude and x != fid]
            if dropped:
                notes.append("依赖它的功能也一并复原：%s" % "、".join(dropped))
        notes.append("还原来源：%s" % backup_dir_for(rom_path))
        return out, notes

    # 没有备份：不能安全复原。底本可能自带同款补丁字节（例如初稿自带八方向），
    # 图鉴还会重排整个 ROM，单凭当前字节无法判断补丁是谁装上去的。
    raise patch_mod.PatchError(
        "找不到这份 ROM 的复原备份（按字节 SHA256 和同目录 .mm3restore 文件夹查找）。\n"
        "为了精确恢复到打补丁前的状态，请用原版 ROM 在本工具重新执行一次安装"
        "（会自动保存备份），然后对生成的文件使用复原。\n"
        "旧版工具生成的 ROM 没有备份，无法安全复原。")
