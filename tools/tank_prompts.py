"""Native 4bpp BG3 prompts. Each string is one row of a bitmap glyph."""
from struct import pack

# Nine-pixel strokes in the original white-on-green palette.
GLYPHS = {
    "整": [0x044,0x1f7,0x0ca,0x155,0x0ea,0x1ff,0x010,0x05c,0x1ff],
    "理": [0x1df,0x095,0x09f,0x1d5,0x09f,0x084,0x09f,0x1c4,0x03f],
    "说": [0x088,0x054,0x01f,0x191,0x09f,0x08a,0x0aa,0x0ca,0x013],
    "明": [0x1cf,0x149,0x14f,0x1c9,0x14f,0x149,0x1c9,0x011,0x023],
    "切": [0x080,0x0bf,0x089,0x1c9,0x089,0x0a9,0x0c9,0x011,0x026],
    "换": [0x090,0x09c,0x1e4,0x0be,0x0ea,0x1aa,0x0ff,0x094,0x1a3],
}


SELECT = (
    0xFFFFFFFF, 0x2222EEEE, 0x66662EEE, 0x555562EE, 0x155562EE, 0x515562EE, 0x515562EE, 0x155562EE,
    0xFFFFFFFF, 0x22222222, 0x66666666, 0x55555555, 0x11115511, 0x55515155, 0x55515555, 0x11115511,
    0xFFFFFFFF, 0x22222222, 0x66666666, 0x55555555, 0x55555151, 0x55555155, 0x55555155, 0x55555155,
    0xFFFFFFFF, 0x22222222, 0x66666666, 0x55555555, 0x15511111, 0x51555551, 0x51555551, 0x51551111,
    0xFFFFFFFF, 0x22222222, 0x66666666, 0x55555555, 0x11115511, 0x51555155, 0x51555555, 0x51555555,
    0xFFFFFFFF, 0xEEEE2222, 0xEEE24666, 0xEE245555, 0xEE345551, 0xEE345555, 0xEE345555, 0xEE345555,
    0x555562EE, 0x515562EE, 0x155562AA, 0x55556255, 0x55554255, 0x44442555, 0x33325555, 0x55555555,
    0x55515155, 0x55515155, 0x11115511, 0x55555555, 0x55555555, 0x44444444, 0x33333333, 0x55555555,
    0x55555155, 0x55555155, 0x51111151, 0x55555555, 0x55555555, 0x44444444, 0x33333333, 0x55555555,
    0x51555551, 0x51555551, 0x15511111, 0x55555555, 0x55555555, 0x44444444, 0x33333333, 0x55555555,
    0x51555555, 0x51555155, 0x51555511, 0x55555555, 0x55555555, 0x44444444, 0x33333333, 0x55555555,
    0xEE345555, 0xEE345555, 0xAA345555, 0x55345555, 0x55345555, 0x55534444, 0x55553333, 0x55555555,
)


def tiles(select_words=SELECT):
    pixels = [[0] * 200 for _ in range(16)]
    for y, row in enumerate(pixels):
        for left, right in [(0, 71), (72, 119), (120, 199)]:
            row[left:right+1] = [int("fe25bbbbbbbb5255"[y], 16)] * (right-left+1)
            row[right] = int("fee2555555552555"[y], 16)
        # Frame edges are opaque. Match the right margin of the bottom screen.
        if y < 2:
            row[136:192] = [14] * 56
        edge = (192,192,194,195,196,197,197,197,197,197,197,196,195,194,192,192)[y]
        row[edge:] = [5] * (200-edge)
        if 2 <= y <= 13:
            row[edge-2:edge] = [2, 3]
        for x in range(48):
            row[x] = (select_words[y//8*48+x//8*8+y%8] >> (4*(x%8))) & 15
        for x, c in enumerate((
            "ffff32222223ffff","eee3255555523eee","ee253333333352ee",
            "e25331333331352e","e25333133313352e","e25333313133352e",
            "e25333331333352e","e25333331333352e","e25333331333352e",
            "e25333331333352e","aa253333333352aa","5552555555552555",
            "5555422222245555","5555544444455555","5555555555555555","5555555555555555",
        )[y]):
            row[72+x] = int(c, 16)
            row[120+x] = 3 if c == "1" else int(c, 16)
        # Use the same grey fill as the two circular keycaps.
        if 3 <= y <= 10:
            for x in range(4, 43):
                if row[x] == 5:
                    row[x] = 3
        if 3 <= y <= 9:
            dx = abs(6-y)
            row[128-dx] = row[128+dx] = 1
    latin = {"O": (14,17,17,17,17,17,14), "N": (17,25,25,21,19,19,17),
             "/": (1,2,2,4,8,8,16), "F": (31,16,16,30,16,16,16)}
    for n, ch in enumerate("ON/OFF"):
        for y, mask in enumerate(latin[ch], 5):
            for dx in range(5):
                if mask & (16 >> dx):
                    pixels[y][159+6*n+dx] = 1
    for x, char in zip((49, 60, 93, 105, 137, 148), "整理切换说明"):
        for y, mask in enumerate(GLYPHS[char], 4):
            width = 9
            for dx in range(width):
                if mask & (1 << (width-1-dx)):
                    pixels[y][x+dx] = 1
    for y in (0, 8):
        for x in range(0, 200, 8):
            yield b"".join(pack("<I", sum(row[x+i] << (4*i) for i in range(8)))
                           for row in pixels[y:y+8])

def install_prompts(emit, runs, image):
    # Each 76-byte resource record has a NUL-terminated path. Keep the path,
    # terminator and metadata intact. Only use verified zero padding.
    for i, tile in enumerate(tiles()):
        addr = 0x2101044 + 76*i
        off = addr-0x2000000
        assert 0 in image[off-32:off] and not any(image[off:off+32])
        if addr not in runs:
            runs[addr] = dict(offset=addr, old="00"*32)
        runs[addr]["new"] = tile.hex()

    emit(0x20f0d58, """
        push {r4,r5,r6,r7,lr}
        bl 0x2024c38
        push {r0,r1,r2,r3}
        bl 0x20f1660
        pop {r0,r1,r2,r3}
        pop {r4,r5,r6,r7,pc}
    """)
    # Only the item list and its sorting dialog can display all three keys.
    # Other screens with the original Y hint get SELECT plus X.
    emit(0x20f1d90, """
        ldr r1, [r5, #0x50]
        cmp r1, #0x65
        beq item
        cmp r1, #0xf2
        beq item
        cmp r1, #0xf9
        beq done
        subs r1, #0xff
        cmp r1, #0x1a
        beq 0x20f1dac
    other:
        movs r2, #0
    item:
        cmp r5, #0
    done:
        bx lr
    """)
    emit(0x20f1dac, """
        ldr r3, [r5, #0x2c]
        lsrs r3, r3, #1
        bx lr
    """)
    # Character equipment uses a second X tile. Return Z for either ID,
    # loading the roster index without changing the comparison flags.
    emit(0x20f1c1a, """
        cmp r1, r7
        beq match
        ldr r3, character
        cmp r1, r3
    match:
        ldr r1, [r5, #0x20]
        bx lr
        nop
    character: .word 0x91f4
    """)
    emit(0x20f1660, """
        push {lr}
        bl 0x20f1704
        ldr r4, map
        ldr r6, first
        bl 0x20f0878
        ldr r0, bg
        ldrh r1, [r0, #12]
        ldr r7, xkey
        bl 0x20f1c1a
        bne done
        cmp r1, #12
        bhs xonly
        lsls r1, r1, #2
        movs r2, r5
        b lookup
        .space 8
    lookup:
        adds r2, #0xc8
        ldr r2, [r2, r1]
        bl 0x20f1d90
        beq equipment
        ldrh r0, [r0]
        subs r7, #6
        cmp r0, r7
        bne xonly
        movs r7, #25
        cmp r2, #2
        beq draw
        b ordinary
        .space 14
    ordinary:
        adds r4, #12
        movs r7, #9
        b draw
    equipment:
        cmp r2, #2
        bne xonly
        adds r4, #18
        adds r6, #9
        movs r7, #16
        b draw
    xonly:
        adds r4, #30
        adds r6, #15
        movs r7, #10
        b draw
        .space 14
    draw:
        bl 0x20f27b8
        bl 0x20f7e20
    done:
        pop {pc}
        .balign 4
    map: .word 0x06201d8e
    first: .word 0x93ce
    bg: .word 0x062005a0
    xkey: .word 0x9099


    """)
    emit(0x20f27b8, """
        push {r4,r5,r6,r7,lr}
        ldr r0, src
        ldr r1, dest
        movs r2, #50
    loop:
        ldmia r0!, {r4,r5,r6,r7}
        stmia r1!, {r4,r5,r6,r7}
        ldmia r0!, {r4,r5,r6,r7}
        stmia r1!, {r4,r5,r6,r7}
        adds r0, #44
        subs r2, #1
        bne loop
        pop {r4,r5,r6,r7,pc}
        .balign 4
    src: .word 0x02101044
    dest: .word 0x0620f9c0
    """)
    emit(0x20f7e20, """
        movs r2, r7
    next:
        movs r0, r4
        adds r0, #64
        movs r1, r6
        adds r1, #25
    loop:
        strh r6, [r4]
        strh r1, [r0]
        adds r4, #2
        adds r0, #2
        adds r6, #1
        adds r1, #1
        subs r7, #1
        bne loop
        cmp r2, #9
        bne finish
        adds r6, #6
        movs r2, #0
        movs r7, #10
        b next
    finish:
        bx lr
    """)
    # Restore only our own BG3 entries to the original sequential tile IDs.
    emit(0x20f0878, """
        movs r0, r4
        movs r1, #2
    row:
        movs r2, #25
    loop:
        ldrh r3, [r0]
        subs r3, r3, r6
        cmp r3, #50
        bhs skip
        lsls r3, r0, #21
        lsrs r3, r3, #22
        strh r3, [r0]
    skip:
        adds r0, #2
        subs r2, #1
        bne loop
        adds r0, #14
        subs r1, #1
        bne row
        bx lr
    """)
