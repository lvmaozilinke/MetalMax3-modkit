# -*- coding: utf-8 -*-
"""由两个 ARM9 镜像生成一个功能 JSON。

用法：
    python tools/make_feature.py 纯净镜像.bin 改好的镜像.bin features/新功能.json \
        --id my_feature --label "界面上的名字" --description "一句话说明"

镜像可用 modkit.rom.decode_image(ROM) 得到，或直接用本仓库流程导出的 .bin。
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

BASE = 0x02000000


def runs(a, b, max_gap=0):
    """把逐字节差异合并成连续段；max_gap>0 时允许把相距很近的差异并成一段。"""
    out = []
    i, n = 0, min(len(a), len(b))
    while i < n:
        if a[i] == b[i]:
            i += 1
            continue
        j = i
        while j < n:
            if a[j] != b[j]:
                j += 1
                continue
            gap = 0
            while j + gap < n and a[j + gap] == b[j + gap] and gap <= max_gap:
                gap += 1
            if gap > max_gap:
                break
            j += gap
        out.append({"offset": BASE + i, "old": a[i:j].hex(), "new": b[i:j].hex()})
        i = j
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("clean")
    ap.add_argument("patched")
    ap.add_argument("output")
    ap.add_argument("--id", required=True)
    ap.add_argument("--label", default="")
    ap.add_argument("--description", default="")
    ap.add_argument("--base", type=lambda s: int(s, 0), default=BASE)
    args = ap.parse_args(argv)

    with open(args.clean, "rb") as fp:
        a = fp.read()
    with open(args.patched, "rb") as fp:
        b = fp.read()
    if len(a) != len(b):
        raise SystemExit("两个镜像长度不同（%d vs %d），无法生成字节级补丁" % (len(a), len(b)))

    data = {
        "id": args.id,
        "label": args.label or args.id,
        "description": args.description,
        "requires": [],
        "base": args.base,
        "runs": runs(a, b),
    }
    with open(args.output, "w", encoding="utf-8") as fp:
        json.dump(data, fp, ensure_ascii=False, indent=1)
    print("已写入 %s：%d 段，%d 字节" % (
        args.output, len(data["runs"]), sum(len(r["new"]) // 2 for r in data["runs"])))


if __name__ == "__main__":
    main()
