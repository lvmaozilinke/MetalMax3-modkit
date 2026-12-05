"""Install the validated 87-page, two-slot Help runtime after ARM9 byte patches."""
from hashlib import sha256
import json
from pathlib import Path
import struct

from .. import compat
from .guide_layout import M, LO, HI, OLDEND, SNAPSHOT, SNAP_PAD, U, W, branch, link, slide
from .guide_payload import build_payload, detach_roots
from .guide_code import relocate_resident, build_allocator
from .guide_lazy_resource import make_split, PAGE_COUNT, PAGE_SIZE
from .guide_rom import pack_rom

LEGACY_SHA = "bddd09297d34a9341edddae986d1c6510eb9afe8d9d9d5ba458738546c8e4856"
ALLOCATOR_SHA = "b7d89efcca78ae26d5548572dcc0dcd32d31388d6ff496ef9d24010e698f9e5c"
RUNTIME_SHA = "5db8a4e0fee7959ec68563cee1366a9d66346de956e488ec26c628d6a2e9418a"
BASE_FID = 1824
FID_OFFSETS = (476, 480)
ARENA = 0x02296B40
FOLDER = "MM3Guide"
HERE = Path(__file__).resolve().parent


class InstallError(ValueError):
    """Unsupported layout, incomplete previous installation or corrupted assets."""


def sha(data):
    return sha256(data).hexdigest()


def runtime(fid):
    if not 0 <= fid <= 0xFFFF - PAGE_COUNT:
        raise InstallError("NitroFS 文件编号不足以追加图鉴资源。")
    spec = json.loads((HERE / "runtime.json").read_text(encoding="utf-8"))
    code = bytearray((HERE / "runtime.bin").read_bytes())
    if sha(code) != RUNTIME_SHA or spec["runtime_sha"] != RUNTIME_SHA:
        raise InstallError("随工具箱提供的按需运行时文件校验失败，请重新解压工具箱。")
    for off in FID_OFFSETS:
        if U(code, off) != (0x7FFF0000 | BASE_FID):
            raise InstallError("按需运行时文件的资源编号位置不匹配。")
        struct.pack_into("<H", code, off, fid)
    return spec, bytes(code)


def legacy_catalog_matches(resident):
    """Before an old resident refresh, make sure it won't erase custom guide content."""
    return (resident.ramAddress == M
            and bytes(resident.data[LO-M:HI-M])
            == compat.hotfixed_resident()[LO-M:HI-M])


def installed(source):
    """Return False for a ROM with no lazy folder; reject partial/foreign lazy builds."""
    nds, _ = compat._vendor_modules()
    rom = nds.NintendoDSRom(bytes(source))
    folders = [folder for name, folder in rom.filenames.folders if name == FOLDER]
    if not folders:
        return False
    if len(folders) != 1:
        raise InstallError("发现重复的按需图鉴资源目录，未输出 ROM。")
    folder = folders[0]
    fid = folder.firstID
    spec, entry_code = runtime(fid)
    expected = ["metadata.bin", *(f"text-{i:02}.bin" for i in range(PAGE_COUNT))]
    sections = rom.loadArm9().sections
    if folder.folders or folder.files != expected or fid + len(expected) != len(rom.files) or len(sections) != 4:
        raise InstallError("已装按需图鉴的资源布局不同（可能是实验版或不完整），未覆盖。")
    main, itcm, _, res = sections
    data = bytearray(res.data)
    offset = spec["entry"] - M
    if (res.ramAddress != M or len(data) != ARENA-M
        or bytes(data[offset:offset+len(entry_code)]) != entry_code
        or U(main.data,0x2003E6C-main.ramAddress) != ARENA
        or branch(main.data,0x206592E-main.ramAddress,0x206592E) != (slide(0x22AE460),False)
        or U(itcm.data,0x1FFC824-itcm.ramAddress) != spec["symbols"]["enter"]):
        raise InstallError("已装按需图鉴的运行时或钩子不匹配，未覆盖。")
    for at in FID_OFFSETS:
        struct.pack_into("<H", data, offset+at, BASE_FID)
    resources = rom.files[fid:]
    if (sha(data) != spec["resident_sha"] or len(resources[0]) != 45672
        or any(len(page) != PAGE_SIZE for page in resources[1:])
        or sha(b"".join(resources)) != spec["resource_sha"]):
        raise InstallError("已装按需图鉴的驻留段或文字资源不同，未覆盖。")
    return True


def build(source):
    """Upgrade a verified legacy guide while preserving the original NitroFS and other patches."""
    if not __debug__:
        raise InstallError("按需图鉴需要开启构建校验，请勿使用 python -O。")
    source = bytes(source)
    if installed(source):
        return source, 0
    nds, _ = compat._vendor_modules()
    import ndspy
    from ndspy._common import crc16
    rom = nds.NintendoDSRom(source)
    code = rom.loadArm9()
    if len(code.sections) != 4:
        raise InstallError("找不到安装完整的旧图鉴，不能转换为按需版。")
    main, itcm, _, res = code.sections
    if res.ramAddress != M or sha(res.data) != LEGACY_SHA:
        raise InstallError('旧图鉴驻留段与支持的布局不同，未输出 ROM。')
    b = bytearray(res.data)
    catalog = build_payload(b)
    moved_sites = relocate_resident(b)
    main.data=bytearray(main.data)
    itcm.data=bytearray(itcm.data)
    assert branch(main.data,0x206592e-main.ramAddress,0x206592e)==(0x22ae460,False)
    link(main.data,0x206592e-main.ramAddress,0x206592e,slide(0x22ae460))
    old = main.ramAddress
    if sha(main.data[0x26998:0x26AA8]) != ALLOCATOR_SHA:
        raise InstallError('底本的图鉴内存分配入口已改动，不能安全安装按需版。')
    clone_at, alloc = build_allocator(main)
    entry = clone_at + len(alloc)
    fid = len(rom.files)
    patch_entries = detach_roots(b)
    assert dict(patch_entries)=={0x228bb10:0x19064,0x228bf68:0}
    split=make_split(catalog)
    spec, entry_code = runtime(fid)
    assert (entry, clone_at) == (spec['entry'], spec['alloc'])
    assert sha(split.navigation_rows + b''.join(split.navigation_strings.values())) == spec['nav_sha']
    assert sha(b''.join((split.metadata, *split.pages))) == spec['resource_sha']
    symbols = spec['symbols']
    assert branch(b,0x2284bba-M,0x2284bba) is None and bytes(b[0x2284bba-M:0x2284bbe-M]) == bytes.fromhex('20686062')
    link(b,0x2284bba-M,0x2284bba,symbols['pick']&~1)
    assert bytes(b[0x228bac0-M:0x228bac8-M])==bytes.fromhex('002800d47047f0b5')
    b[0x228bac0-M:0x228bac4-M]=bytes.fromhex('004b1847') # ldr r3,[pc,#0]; bx r3
    W(b,0x228bac4-M,symbols['text'])
    assert U(itcm.data,0x1ffc824-itcm.ramAddress)==0x2284a81
    W(itcm.data,0x1ffc824-itcm.ramAddress,entry|1)
    prefix=bytes(b[:LO-M]); suffix=bytes(b[HI-M:])
    assert M+len(prefix)+len(suffix)+SNAP_PAD+1024==clone_at
    assert slide(SNAPSHOT)%32==0
    res.data=prefix+suffix+bytes(SNAP_PAD+1024)+bytes(alloc)+entry_code
    arena=(M+len(res.data)+31)&~31
    res.data+=bytes(arena-M-len(res.data))
    assert U(main.data,0x2003e6c-old)==OLDEND
    W(main.data,0x2003e6c-old,arena)
    named=[('metadata.bin',split.metadata)]+[(f'text-{i:02}.bin',v) for i,v in enumerate(split.pages)]
    dest = pack_rom(source, rom, code, itcm, res, named, fid, ndspy, crc16)
    if not installed(dest):
        raise InstallError("按需图鉴装后校验失败，未输出 ROM。")
    return dest, OLDEND - arena
