"""Byte-guarded ARM9 patch for the accepted on-demand catalog V2.

Coordinates below are in the relocated lazy layout. The original two-slot
runtime is retained as the canonical revision for historical ROM validation;
the installer applies these ranges only after the verified display fixes.
"""

# section index, RAM address, canonical bytes, accepted V2 bytes
RANGES = (
    # Scope the 8 KiB workspace to catalog preview.
    (0, 0x0202DA90,
     'f8f782ff',
     '57f2befc'),
    # Sparse display snapshot; check before writing video state.
    (3, 0x02285210,
     '000000000000000000000000000000000000000000000000000000000000000000000000'
     '000000000000000000000000000000000000000000000000000000000000000000000000'
     '000000000000000000000000000000000000000000000000000000000000000000000000'
     '000000000000000000000000000000000000000000000000000000000000000000000000'
     '000000000000000000000000000000000000000000000000000000000000000000000000'
     '000000000000000000000000000000000000000000000000000000000000000000000000'
     '000000000000000000000000000000000000000000000000000000000000000000000000'
     '000000000000000000000000000000000000000000000000000000000000000000000000'
     '000000000000000000000000000000000000000000000000000000000000000000000000'
     '000000000000000000000000000000000000000000000000000000000000000000000000',
     'f0b58bb06c462b4d0027012600230a932021002301cd03430139fbd1002b03d00a983043'
     '0a9001377600002ef0d10a9801c400200a900126684628308442e7d31f48874222d0f801'
     '1c49401800f068f800f0bef8441869460a2201c901c4013afbd16e46134d08ce20225b08'
     '05d3202101cd01c40139fbd100e08035013af4d1684628308642eed3384610e00d4800f0'
     '47f800f0a5f844180121043c21600434044d094a01cd01c4013afbd138460bb0f0bd00bf'
     '00a0200600130000281300004001000000b3000000280000f0b5044604380268012a1ad0'
     '2046283005460746002608cc20225b0808d304b42022286801c10435013afad104bc03e0'
     '202040c10138fcd1013aeed1bc42ead3f0bd034a01cc01c1013afbd1f0bd00bf00280000'
     '70b5044611f0b4f9002804d00546002640c5043cfcd170bd000000000000000070b5fff7'
     '5dff00280bd0064d28602046fff78efb2868002803d000212960a1f5bbfc70bdd0532802'),
    # Snapshot dispatch.
    (3, 0x02285390,
     '00000000000000000000000000000000',
     '0249086800220a60704700bfd0532802'),
    # Snapshot restore.
    (3, 0x022853E0,
     '0000000000000000000000000000000000000000000000000000000000000000',
     '002803d007461321090270470bb0f0bd002803d007461321090270470bb0f0bd'),
    # Snapshot completion and cleanup.
    (3, 0x02285410,
     '000000000000000000000000000000000000000000000000000000000000000000000000'
     '00000000000000000000000000000000',
     '0a4a1268002a0ed06b46d21a01239b029a4208d82a7e112a05d101225203904201d91046'
     'e860024a104700bf6c58280299690202'),
    # Catalog workspace sizing and allocation preflight.
    (3, 0x022857A0,
     '000000000000000000000000000000000000000000000000000000000000000000000000'
     '000000000000000000000000000000000000000000000000000000000000000000000000'
     '000000000000000000000000000000000000000000000000000000000000000000000000'
     '00000000000000000000000000000000',
     '10b50022016d8907890f022904d003290ed1c16d00290bd0426e042a06d9043a08218902'
     '8a4203d90a0001e00022d2430446a8342260a8f533fc10bd2a99002918d015d470b50d46'
     '10f05aff00280dd00446284610f054ff0546002d01d0a1f573fa2046a1f570fa284670bd'
     '002070bd0020704710b510f07af810bd'),
    # Catalog-only decode scope, restored on return.
    (3, 0x02285830,
     '000000000000000000000000000000000000000000000000',
     '70b5044c25686e462660a8f5f1fd256070bd00bf6c582802'),
    # Try placing the compact snapshot at the heap tail.
    (3, 0x02285C4E,
     'a0f5a3fe',
     '00f02ff8'),
    # Tail placement fallback.
    (3, 0x02285CB0,
     '000000000000000000000000000000000000000000000000',
     '10b504460021081a10f0f2fc002802d1204610f0edfc10bd'),
    # Snapshot entry.
    (3, 0x02286084,
     'a0f506fe',
     'fff784f9'),
    # Unbind old preview animation before normal renderer cleanup.
    (3, 0x022880B6,
     'a7f515fd',
     '00f011f8'),
    # Verified native destructor, reconstruction and fallback.
    (3, 0x022880DC,
     'c046c046c046c046c046c046c046c046c046c046c046c046c046c046c046c046c046c046'
     'c046c046c046c046c046c046c046c046',
     '70b5040018300500e96800290cd06968a14209d12968064eb14205d1a7f5c2fe2800a7f5'
     '0dfe2e602000a7f5edfc70bd98b00f02'),
    # Sparse snapshot support.
    (3, 0x022957F2,
     '044804496918044a054b9847',
     'c046c046c046c046c046c046'),
    # Sparse snapshot support.
    (3, 0x02295854,
     '609aff01',
     'dd522802'),
    # Sparse snapshot support.
    (3, 0x02295894,
     '609aff01',
     'dd522802'),
    # Catalog workspace preflight call site.
    (3, 0x022958E2,
     '98f5adfb299800280dd000f00ff8',
     'eff75dff299800280dd0eff776ff'),
    # Catalog decode scope call site.
    (3, 0x022958FC,
     '98f590fd',
     'eff798ff'),
    # Sparse snapshot cleanup in lazy Help runtime.
    (3, 0x022967CE,
     '2046674b9847',
     'eef7bffdc046'),
    # Remove old two-slot text caching state.
    (3, 0x02296846,
     '544828180021016041608160',
     'c046c046c046c046c046c046'),
    # Read just the requested text page into scratch.
    (3, 0x022968B0,
     '394976183268824217d07268824216d0b76801235f40bb000021',
     '374bc01829460122d20200f03af8002831d06005400d401931e0'),
    # Allocate metadata without the two text cache slots.
    (3, 0x022969A0,
     '74c20000',
     '68b20000'),
)


def set_revision(main, resident, enabled, *, check_only=False):
    """Reject mixed or unknown patches, then optionally convert both sections."""
    buffers = {0: (main.ramAddress, main.data), 3: (resident.ramAddress, resident.data)}
    states = set()
    edits = []
    for section, address, canonical, accepted in RANGES:
        base, data = buffers[section]
        at = address - base
        old, new = bytes.fromhex(canonical), bytes.fromhex(accepted)
        current = data[at:at+len(old)] if at >= 0 else b""
        if current not in (old,new):
            raise ValueError(f"图鉴 V2 校验发现不兼容的指令：0x{address:08X}，未覆盖 ROM。")
        states.add(current == new)
        edits.append((data, at, new if enabled else old))
    if len(states) != 1:
        raise ValueError("检测到不完整的图鉴 V2 安装，未覆盖 ROM。")
    is_v2 = states.pop()
    if check_only:
        return is_v2
    if is_v2 == enabled:
        return False
    for data, at, replacement in edits:
        data[at:at+len(replacement)] = replacement
    return True
