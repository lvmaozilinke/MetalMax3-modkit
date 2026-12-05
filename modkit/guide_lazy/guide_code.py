"""Relocate the known resident code and build the catalog-only allocator."""
import struct
from .guide_layout import M, LO, HI, OLDEND, SNAP_PAD, CUT, U, H, W, branch, link, slide

def relocate_resident(b):
    for o in range(0,len(b)-3,4):
        if LO-M<=o<HI-M:continue
        v=U(b,o)
        if HI<=v<OLDEND: W(b,o,slide(v))
    thumb_sites_out=[0x2284ace,0x2284c9e,0x2284f92,0x2285030,0x22860bc,0x22861d2,0x22863e0,0x228815e,0x22898e2,0x228bc5c,0x228be72]
    found_head=[a for a in range(M,LO-2,2) if (q:=branch(b,a-M,a)) and HI<=q[0]<OLDEND]
    assert found_head==thumb_sites_out,found_head
    code_ranges=[(HI,0x22a51da),(0x22a5200,0x22a5360),(0x22a59e0,0x22a5a24),(0x22a5a60,0x22a5adc),(0x22a5b60,0x22a5bb4),(0x22a6060,0x22a617c),(0x22ae460,0x22ae470),(0x22ae560,0x22ae610),(0x22ae760,0x22ae898),(0x22ae900,0x22ae9a0),(0x22ae9c0,0x22aeb1c)]
    moved_sites=[]
    for left,right in code_ranges:
        for x in range(left,right-2,2):
            q=branch(b,x-M,x)
            if q:
                t,s=q
                if not HI<=t<OLDEND:
                    assert t<M or t<LO, (hex(x),hex(t))
                    moved_sites.append((x,t,s))
    for x in thumb_sites_out:
        t,s=branch(b,x-M,x)
        link(b,x-M,x,slide(t),s)
    for x,t,s in moved_sites:
        link(b,x-M,slide(x),t,s)
    return moved_sites

def build_allocator(main):
    # Guard against accumulator retry on insufficient memory: a local clone fixes
    # only the failure epilogue. The battle allocator itself remains byte-identical.
    alloc_0=0x2026998
    alloc_end=0x2026aa8
    clone_at=OLDEND-CUT+SNAP_PAD
    old=main.ramAddress
    alloc=bytearray(main.data[alloc_0-old:alloc_end-old])
    assert H(alloc,0x2026a88-alloc_0)==0x2c00 and H(alloc,0x2026a8a-alloc_0)==0xd102
    struct.pack_into('<HHH',alloc,0x2026a88-alloc_0,0xe003,0x46c0,0x46c0)
    struct.pack_into('<H',alloc,0x2026a8e-alloc_0,0x46c0)
    for x in range(alloc_0,alloc_end-3,2):
        if x==0x2026a8c: continue
        q=branch(main.data,x-old,x)
        if q:
            t,s=q
            assert t in (0x2004984,0x2004998,0x2026aa8),(hex(x),hex(t))
            link(alloc,x-alloc_0,clone_at+x-alloc_0,t,s)
    return clone_at, bytes(alloc)

