"""Byte-guarded lazy preview scene suspension (V2 extension)."""

from hashlib import sha256

# Emitted by the checked prototype builder; retain exact tested Thumb bytes.
RANGES = (
    (0x0228A790, "00000000000000000000000000000000000000000000000000000000",
     "10b50bf003f803b4606a002802d102480121016003bc10bd504e2802"),
    (0x0228A7B0, "0000000000000000000000000000000000000000000000000000000000000000",
     "10b50bf011f803b404480168022901d1032100e00021016003bc10bd504e2802"),
    (0x0228A7D4, "0000000000000000000000000000000000000000000000000000000000000000",
     "10b5fdf703fe0fb4044c2068032803d100202060d3f5defe0fbc10bd504e2802"),
    (0x02284D18, "00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000",
     "2a9970b504000d0000f05dfd002823d1002d20d4002c1ed0104e306801281ad10f480088002816d00e480068000412d40d4800680d4988420dd10020d9f5d0fb09480068002806d1022030602000290000f039fd00e0002070bd00bf504e280296c01902ecc0190214c1190220303602"),
    (0x02284BCE, "10f0e5fd",
     "05f0dffd"),
    (0x02284BE6, "10f0f7fd",
     "05f0e3fd"),
    (0x0228BDAA, "fcf719fb",
     "fef713fd"),
    (0x022958EC, "eff776ff",
     "eff714fa"),
)

# Older accepted layouts precede the display/V2 hooks at these sites.
# These bytes are allowed only when detecting an absent extension.
_PRE_V2 = {
    0x02284BCE: bytes.fromhex("00f0d7fc"),
    0x02284BE6: bytes.fromhex("00202062"),
    0x022958EC: bytes.fromhex("00f00ff8"),
}


def validate_scene_engine(main):
    """Do not call an altered native map suspend/restore implementation."""
    bounds = (
        (0x0205E4F8, 0x0205E67C, "7e4549cf21bc3a3dfb7998477c5512f020daf4f32d63bc91c37fd997534a48c8"),
        (0x02068908, 0x02068938, "1b732b48945a181f4c9dd4f6a743ca512fb9a63d716e018d192a4889c587cfcf"),
    )
    for start, end, expected in bounds:
        at = start - main.ramAddress
        code = bytes(main.data[at:at + end - start]) if at >= 0 else b""
        if sha256(code).hexdigest() != expected:
            raise ValueError("地图暂卸载或恢复函数与已验证底本不同，未覆盖 ROM。")


def set_scene_revision(resident, enabled, *, check_only=False):
    """Accept only an intact old or new extension; never repair a mixed install."""
    states, edits = set(), []
    for address, canonical, accepted in RANGES:
        at = address - resident.ramAddress
        old, new = bytes.fromhex(canonical), bytes.fromhex(accepted)
        current = resident.data[at:at + len(old)] if at >= 0 else b""
        if current not in (old, new, _PRE_V2.get(address)):
            raise ValueError(f"图鉴延迟卸载代码不兼容（0x{address:08X}），未覆盖 ROM。")
        states.add(current == new)
        edits.append((at, new if enabled else old, current == old))
    if len(states) != 1:
        raise ValueError("图鉴延迟卸载安装不完整，未覆盖 ROM。")
    was_enabled = states.pop()
    if check_only:
        return was_enabled
    if was_enabled == enabled:
        return False
    if enabled and not all(canonical for _, _, canonical in edits):
        raise ValueError("图鉴延迟卸载要求先安装完整 V2 前置代码，未覆盖 ROM。")
    for at, data, _ in edits:
        resident.data[at:at + len(data)] = data
    return True
