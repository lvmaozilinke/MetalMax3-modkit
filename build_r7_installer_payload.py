"""Create a reproducible R7 installer payload from pinned local QA ROMs."""
import json
import sys
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from modkit import compat, patch, rom
from modkit import guide_r7

STOCK = "490d2c5ca20a7386333e5802f97bb624059aaddf0870730679ff40977eb9fab4"
REPACK = "98a56afd4d8f27b37fb23d4b4a346c25aa465d40721f1c13c098b3ec06bd028c"
FIDS = {5: "LC12.NFTR", 7: "dummy.txt", 9: "pack_data.pak", 1442: "Menu/pack_data.pak"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(x):
    return sha256(x).hexdigest()


def build(stock, verified, target):
    require(digest(stock) == STOCK, "stock fingerprint mismatch")
    require(digest(verified) == REPACK, "R7 reference fingerprint mismatch")
    nds, _ = compat._vendor_modules()
    from ndspy import fnt
    a, b = nds.NintendoDSRom(stock), nds.NintendoDSRom(verified)
    stock_image, r7_image = rom.decode_image(stock), rom.decode_image(verified)
    require(fnt.save(a.filenames) == fnt.save(b.filenames), "NitroFS names changed")
    require(len(a.files) == len(b.files) == 1824, "file count mismatch")
    require({i for i,(x,y) in enumerate(zip(a.files,b.files)) if x!=y} == set(FIDS),
            "unexpected changed assets")
    require(a.arm7 == b.arm7 and a.arm9OverlayTable == b.arm9OverlayTable
            and a.arm7OverlayTable == b.arm7OverlayTable, "unrelated ARM/overlay changed")
    require(all(b.filenames.filenameOf(i) == name for i,name in FIDS.items()), "FIDs changed")
    require(len(stock_image) < len(r7_image), "expected extra ITCM bytes")
    run_list = []
    occupied = set()
    for feature in patch.load_features():
        for run in feature["runs"]:
            address = run["offset"]
            i = address - feature.get("base", 0x02000000)
            new = bytes.fromhex(run["new"])
            old = bytes(r7_image[i:i+len(new)])
            require(len(old) == len(new), "truncated run")
            require(old in patch.old_variants(run) or old == new, "unknown feature byte variant")
            require(stock_image[i:i+len(new)] == old, "feature and R7 overlap")
            span = set(range(i, i+len(new)))
            require(not (occupied & span), "overlapping feature runs")
            occupied.update(span)
            if old != new:
                run_list.append((i, old.hex(), new.hex()))
    payload = {"arm9.bin": bytes(b.arm9), **{f"fid-{i}.bin": bytes(b.files[i]) for i in FIDS}}
    manifest = dict(stock=STOCK, ref=REPACK, files={i:[v, digest(b.files[i])] for i,v in FIDS.items()},
                    image=digest(r7_image), arm7=digest(b.arm7), ov9=digest(b.arm9OverlayTable),
                    ov7=digest(b.arm7OverlayTable), fnt=digest(bytes(fnt.save(b.filenames))),
                    survey_site=guide_r7.SURVEY_SITE,
                    survey=r7_image[guide_r7.SURVEY_SITE:guide_r7.SURVEY_SITE+4].hex(),
                    module=r7_image[guide_r7.HELP_SITE:guide_r7.HELP_SITE+4].hex(),
                    bank=b.files[7][guide_r7.BANK:guide_r7.BANK+32].hex(), runs=run_list)
    payload["manifest.json"] = json.dumps(manifest,sort_keys=True,separators=(",", ":")).encode()
    with ZipFile(target, "x") as z:
        for name, value in sorted(payload.items()):
            info = ZipInfo(name)
            z.writestr(info, value, compress_type=ZIP_DEFLATED, compresslevel=9)
    print("R7 installer payload SHA256",digest(target.read_bytes()),"size",target.stat().st_size,
          "approved optional runs",len(run_list))


if __name__ == "__main__":
    x,y,z = (Path(p) for p in sys.argv[1:])
    build(x.read_bytes(), y.read_bytes(), z)

