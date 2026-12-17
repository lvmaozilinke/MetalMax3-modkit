"""Generate the tank menu patch from a clean ROM and the bundled feature
(including v14 byte variants).

Requires capstone and keystone-engine (see requirements-dev.txt) and must be
run from the repository root.
"""
import json
import sys
from pathlib import Path

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from keystone import Ks, KS_ARCH_ARM, KS_MODE_THUMB
from modkit.rom import decode_image


def generate(rom):
    previous = Path("features/tank_menu_y_switch.json")
    image = decode_image(rom.read_bytes())
    feature = json.loads(previous.read_text(encoding="utf8"))
    runs = {r["offset"]: r for r in feature["runs"]}
    def emit(addr, source):
        code = bytes(Ks(KS_ARCH_ARM, KS_MODE_THUMB).asm(source, addr)[0])
        # Keystone omits .space from the PC of subsequent absolute BLs.
        # Encode each call at its final address and check its target.
        if ".space" in source:
            import re
            targets = re.findall(r"\bbl (0x[0-9a-fA-F]+)", source)
            calls = [i for i in Cs(CS_ARCH_ARM, CS_MODE_THUMB).disasm(code, addr)
                     if i.mnemonic == "bl"]
            assert len(calls) == len(targets)
            for call, target in zip(calls, targets):
                off = call.address - addr
                data = Ks(KS_ARCH_ARM, KS_MODE_THUMB).asm("bl " + target, call.address)[0]
                code = code[:off] + bytes(data) + code[off+4:]
        instructions = code[:len(code) - 4 * (source.count(".word") + source.count(".short"))]
        decoded = list(Cs(CS_ARCH_ARM, CS_MODE_THUMB).disasm(instructions, addr))
        assert sum(i.size for i in decoded) == len(instructions)
        assert all(i.size == 2 or i.mnemonic == "bl" for i in decoded)
        # Keep resource record boundaries, shelf code and its live borrow
        # records (0x020fa7e8..0x020fa827) outside every code fragment.
        layouts = {
            0x2101F10: [(0,44),(76,44),(152,44)],
            0x20F1660: [(0,36),(44,32),(84,32),(124,32)],
            0x20F1704: [(0,32),(40,32),(80,32)],
        }
        if addr not in layouts:
            store_run(addr, code)
            return
        end = 0
        for start, size in layouts[addr]:
            assert not any(code[end:start])
            off = addr + start - 0x2000000
            assert not any(image[off:off+size])
            end = start + size
            store_run(addr+start, code[start:end])
        assert len(code) <= end

    def store_run(addr, data):
        if addr not in runs:
            off = addr - 0x2000000
            runs[addr] = dict(offset=addr, old=image[off:off+len(data)].hex(), new=data.hex())
        run = runs[addr]
        size = len(run["new"]) // 2
        assert len(data) <= size, (hex(addr), len(data), size)
        run["new"] = data.ljust(size, b"\0").hex()

    # r4 = keys, r5 = menu, r6 = scratch. Only consume a fresh Y.
    emit(0x20F1704, """
        push {lr}
        ldr r4, keys
        ldr r5, menu
        ldr r6, scratch
        ldrb r0, [r6, #4]
        cmp r0, #0
        beq fresh
        bl 0x2101f10
        b done
    fresh:
        ldrh r0, [r4]
        lsls r0, r0, #20
        bpl done
        ldrb r0, [r5]
        cmp r0, #1
        b part2
        .space 8
    part2:
        bhi done
        movs r1, r0
        ldr r0, [r5, #0x48]
        cmp r1, #0
        beq lists
        cmp r0, #0x28
        bne lists
        bl 0x20f1c00
        b done
    lists:
        bl 0x20f0da8
    done:
        pop {pc}
        .space 14
    keys: .word 0x0212919a
    menu: .word 0x021a47f0
    scratch: .word 0x020f0d68
    """)
    emit(0x20F0DA8, """
        push {lr}
        ldr r1, [r5, #0x50]
        cmp r0, #0x1c
        bne item
        cmp r1, #0xf9
        bne done
        movs r1, #1
        b switch
    item:
        cmp r0, #0x19
        bne done
        cmp r1, #0xf2
        bne done
        movs r1, #0
    switch:
        bl 0x20f24c0
    done:
        pop {pc}
    """)
    # 0x119 is the tab loop. 0x11a dispatches to 0x2083012.
    # +20 selects the vehicle. +30 changes meaning from cell to tab.
    emit(0x20F20CE, """
        movs r0, r4
        movs r1, #0
        bl 0x20f20b0
        pop {pc}
    """)
    emit(0x20F24C0, """
        push {lr}
        ldr r2, [r5, #0x20]
        cmp r2, #12
        bhs done
        lsls r2, r2, #2
        ldr r3, types
        ldr r2, [r3, r2]
        cmp r2, #2
        bne done
        ldr r0, [r5, #0x30]
        cmp r0, #9
        bhs done
        adds r0, #1
        str r0, [r6]
        bl 0x20f90d8
        b 0x20f20ce
    done:
        pop {pc}
        .balign 4
    types: .word 0x021a48b8
    """)
    # View 0x28 stores the last tab at cursor table index 9.
    # Bag has no vehicle preview. Rebuild the Status roster before entering it.
    emit(0x20F90D8, """
        ldr r2, tab
        strb r1, [r2]
        ldrb r0, [r5]
        cmp r0, #1
        beq enter
        cmp r1, #1
        beq equipment
        ldr r0, [r5, #0x20]
        lsls r0, r0, #2
        ldr r2, vehicles
        ldr r0, [r2, r0]
        cmp r0, #20
        bhs cancel
        adds r0, #1
        str r0, [r6, #4]
        movs r0, #4
        str r0, [r5, #0x30]
        movs r0, #100
        b screen
    cancel:
        movs r0, #0
        str r0, [r6]
        bx lr
    equipment:
        strb r1, [r5]
    enter:
        str r1, [r5, #0x30]
        movs r0, #0x8d
        lsls r0, r0, #1
    screen:
        str r0, [r5, #0x50]
        bx lr
        .balign 4
    tab: .word 0x0219f879
    vehicles: .word 0x021a4888
    """)
    # Resolve the saved vehicle ID in the rebuilt roster, not by row number.
    emit(0x2101F10, """
        ldrb r1, [r6, #5]
        adds r1, #1
        strb r1, [r6, #5]
        cmp r1, #90
        bhi abort
        ldr r1, [r5, #0x50]
        cmp r1, #0xfa
        bne wait_tab
        ldr r1, [r5, #0x48]
        cmp r1, #0x1a
        bne done
        subs r0, #1
        ldr r1, vehicles
        movs r2, #4
    find:
        ldr r3, [r1, r2]
        cmp r3, r0
        beq found
        adds r2, #8
        cmp r2, #48
        blo find
        b abort
        .space 34
    abort:
        movs r0, #0
        str r0, [r6]
        str r0, [r6, #4]
        bx lr
    found:
        lsrs r2, r2, #2
        str r2, [r5, #0x30]
        movs r0, #0x8c
        lsls r0, r0, #1
        str r0, [r5, #0x50]
        bx lr
        .space 56
    wait_tab:
        movs r2, #0x8c
        lsls r2, r2, #1
        adds r2, #1
        cmp r1, r2
        bne done
        ldrb r0, [r5]
        cmp r0, #1
        bne done
        movs r0, #0
        str r0, [r6, #4]
        str r0, [r5, #0x30]
        adds r2, #1
        str r2, [r5, #0x50]
    done:
        bx lr
        .balign 4
    vehicles: .word 0x021a4888
    """)
    # Only wrap the two vehicle-list initializers in the 0x11a handler.
    emit(0x2083102, "bl 0x20fa680")
    emit(0x2083120, "bl 0x20fa688")
    emit(0x20FA680, """
        push {lr}
        bl 0x2078ad8
        b restore
        push {lr}
        bl 0x2078ba8
    restore:
        ldr r1, state
        ldr r2, [r1]
        cmp r2, #0
        beq done
        subs r2, #1
        str r2, [r4, #0x30]
        movs r2, #0
        str r2, [r1]
        bl 0x20fa6d4
    done:
        pop {pc}
        .balign 4
    state: .short 0x0d68,0x020f
    """)
    # Rebuild the target list just as the category-change handlers at
    # 0x2082fc0 and 0x2082ff6 do. +0x78 is set before either initializer.
    emit(0x20FA6D4, """
        push {lr}
        ldr r2, [r4, #0x20]
        lsls r2, r2, #2
        ldr r0, vehicles
        movs r3, r0
        ldr r0, [r0, r2]
        ldr r1, [r4, #0x78]
        cmp r1, #0x36
        beq equipment
        ldr r1, [r4, #0x28]
        bl 0x207a6e0
        pop {pc}
    equipment:
        adds r3, #0x30
        ldr r1, [r3, r2]
        bl 0x207b5e0
        pop {pc}
        .balign 4
    vehicles: .word 0x021a4888

    """)
    from tools.tank_prompts import install_prompts
    install_prompts(emit, runs, image)
    for addr, run in runs.items():
        off = addr - 0x2000000
        old = run["old"]
        original = bytes.fromhex(old[0] if isinstance(old, list) else old)
        assert image[off:off+len(original)] == original, hex(addr)
    feature["runs"] = [runs[k] for k in sorted(runs)]
    Path("features/tank_menu_y_switch.json").write_text(
        json.dumps(feature, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
