"""Run with python -m tools.test_tank_switch <clean.nds> [v14.nds]. Requires Unicorn."""
import sys
from itertools import permutations
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_R4, UC_ARM_REG_R0, UC_ARM_REG_R1
from modkit.patch import apply_features, load_features, PatchError
from modkit.rom import decode_image

features = load_features()
def patch(image):
    return apply_features(image, features, ["tank_menu_y_switch"])

base = decode_image(Path(sys.argv[1]).read_bytes())
image, _ = patch(base)
pair = ["cross_vehicle_equip", "tank_menu_y_switch"]
combined, _ = apply_features(base, features, pair)
assert apply_features(base, features, pair[::-1])[0] == combined
assert apply_features(image, features, pair[:1])[0] == combined
shelf, _ = apply_features(base, features, pair[:1])
assert patch(shelf)[0] == combined
assert all(not item["bytes"] for item in apply_features(combined, features, pair)[1])
trio = pair + ["vehicle_drop_shelf"]
expected, _ = apply_features(base, features, trio)
for order in permutations(trio):
    assert apply_features(base, features, order)[0] == expected
    step = base
    for fid in order:
        step, _ = apply_features(step, features, [fid])
    assert step == expected
assert all(not item["bytes"] for item in apply_features(expected, features, trio)[1])
# Shared shelf writes six pairs of pointers, the type and six item IDs here.
assert expected[0xfa7e8:0xfa828] == bytes(64)
print("all three vehicle features passed in every installation order")
assert patch(image)[1][0]["bytes"] == 0
if len(sys.argv) > 2:
    previous = decode_image(Path(sys.argv[2]).read_bytes())
    upgraded, _ = patch(previous)
    assert upgraded == image
    assert apply_features(previous, features, pair)[0] == combined
    assert apply_features(previous, features, trio)[0] == expected
bad = image.copy()
bad[0x83102] ^= 1
try:
    patch(bad)
except PatchError:
    pass
else:
    raise AssertionError("conflict accepted")

u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
u.mem_map(0x2000000, 0x400000)
u.mem_write(0x2000000, bytes(image))
menu, keys = 0x21a47f0, 0x212919a
def put(addr, val, size=4):
    u.mem_write(addr, val.to_bytes(size, "little"))

def read(addr, size=4):
    return int.from_bytes(u.mem_read(addr, size), "little")

# Stub hardware-dependent initialization and force it to overwrite the cell.
refreshes = []
def stub(cpu, addr, size, data):
    if addr in (0x2078ad8, 0x2078ba8):
        put(menu+0x30, 0)
    if addr in (0x207a6e0, 0x207b5e0):
        refreshes.append((addr, cpu.reg_read(UC_ARM_REG_R0), cpu.reg_read(UC_ARM_REG_R1), read(menu+0x30)))
    cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

for addr in (0x207a6e0, 0x207b5e0, 0x20789b8, 0x2079280, 0x2078ad8, 0x2078ba8):
    u.hook_add(UC_HOOK_CODE, stub, begin=addr, end=addr)

def run(start, end):
    u.reg_write(UC_ARM_REG_SP, 0x23ff000)
    u.reg_write(UC_ARM_REG_LR, end | 1)
    u.reg_write(UC_ARM_REG_R4, menu)
    u.emu_start(start | 1, end, count=2000)
    assert u.reg_read(UC_ARM_REG_PC) == end, hex(u.reg_read(UC_ARM_REG_PC))

put(menu, 1)
put(menu+0x20, 3)
put(0x21a48b8+12, 2)
put(0x21a4888+12, 7)
put(menu+0x28, 1)
for view, screen, target, expected in [(28,249,25,242),(25,242,28,249)]:
    for cell in range(9):
        put(menu+0x48, view)
        put(menu+0x50, screen)
        put(menu+0x30, cell)
        for offset in (0,2,4):
            put(keys+offset, 2048, 2)
        run(0x20f1704, 0x23f0000)
        assert read(keys, 6) == 2048 << 16
        assert read(0x219f879, 1) == int(target == 25)
        assert read(menu+0x50) == 0x11a
        run(0x2080e2e, 0x2085534)
        expected_refresh = (0x207a6e0, 7, 1, cell) if target == 25 else (0x207b5e0, 7, 2, cell)
        assert refreshes == [expected_refresh], refreshes
        refreshes.clear()
        assert read(menu+0x48) == target and read(menu+0x50) == expected
        assert read(menu+0x30) == cell and read(menu+0x20) == 3
        run(0x20f1704, 0x23f0000)
        assert read(menu+0x50) == expected
print("18 transitions passed")
for category, direction in enumerate((128, 64, 0)):
    put(menu+0x48, 40)
    put(menu+0x2c, category)
    for offset in (0, 2, 4):
        put(keys+offset, 2048, 2)
    run(0x20f1704, 0x23f0000)
    assert read(keys, 2) == read(keys+4, 2) == direction
    assert read(keys+2, 2) == (2048 | direction)
print("root Y passed")

# Bag entries with the same screen ID as a vehicle must stay in Bag.
put(menu, 0)
put(menu+0x48, 25)
put(menu+0x50, 242)
put(menu+0x30, 5)
put(0x21a48b8+12, 1)
put(keys, 2048, 2)
run(0x20f1704, 0x23f0000)
assert read(menu+0x50) == 242 and read(keys, 2) == 2048
put(0x21a48b8+12, 2)
run(0x20f1704, 0x23f0000)
assert read(menu+0x50) == 100 and read(menu+0x30) == 4
put(menu+0x50, 250)
put(menu+0x48, 26)
put(0x21a4888+12, 1)
put(0x21a4888+4, 7)
run(0x20f1704, 0x23f0000)
assert read(menu+0x50) == 0x118 and read(menu+0x30) == 1
put(menu, 1)
put(menu+0x50, 0x119)
run(0x20f1704, 0x23f0000)
assert read(menu+0x50) == 0x11a and read(menu+0x30) == 0
print("bag and roster passed")

# Real Thumb renderer with a synthetic bottom-screen tilemap.
u.mem_map(0x06200000, 0x20000)
put(menu+0x50, 0xf2)
put(menu+0x20, 1)
put(0x21a48b8+4, 2)
put(0x62005a0, 0x9093, 2)
put(0x62005ac, 0x9099, 2)
run(0x20f1660, 0x23f0000)
assert read(0x6201d8e, 2) == 0x93ce
assert read(0x6201da0, 2) == 0x93d7
assert read(0x620f9c0) == 0xffffffff
put(menu+0x50, 0x65)
run(0x20f1660, 0x23f0000)
assert read(0x6201d8e, 2) == 0x93ce
assert read(0x6201dac, 2) == 0x93dd
assert read(0x6201dfe, 2) == 0x93ff
put(menu+0x50, 0x119)
put(menu+0x2c, 1)
run(0x20f1660, 0x23f0000)
assert read(0x6201d8e, 2) == 0x2c7
assert read(0x6201da0, 2) == 0x93d7
put(menu+0x50, 0xfa)
put(0x62005a0, 0x2092, 2)
run(0x20f1660, 0x23f0000)
assert read(0x6201d8e, 2) == 0x2c7
assert read(0x6201de0, 2) == 0x2f0
assert read(0x6201dac, 2) == 0x93dd
for screen in (0xfa, 0xf8, 0x119):
    put(menu+0x50, screen)
    put(0x21a48b8+4, 1)
    put(0x62005ac, 0x91f4, 2)
    run(0x20f1660, 0x23f0000)
    assert read(0x6201dac, 2) == 0x93dd
    assert read(0x6201da0, 2) == 0x2d0
put(0x62005ac, 0x9099, 2)
put(menu+0x50, 0xf0)
put(0x62005a0, 0x9093, 2)
run(0x20f1660, 0x23f0000)
assert read(0x6201d9a, 2) == 0x93ce
assert read(0x6201dac, 2) == 0x93dd
put(0x62005ac, 0, 2)
run(0x20f1660, 0x23f0000)
assert read(0x6201dac, 2) == 0x2d6
print("prompt rendering and cleanup passed")
