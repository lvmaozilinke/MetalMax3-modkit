"""Extract typed pointer slots and encode typed targets as relative offsets."""
from dataclasses import dataclass
import struct
from .guide_layout import M, LO, HI, U, W

ROOT_SLOTS = (0x228bb10, 0x228bf68)

@dataclass(frozen=True)
class CatalogPayload:
    blob: bytes
    records: tuple[int, ...]
    packed: bytes

def build_payload(b) -> CatalogPayload:
    block=bytes(b[LO-M:HI-M])
    refs = [0x228bf98,0x228bfb0,0x228bfbc,0x228bfc8,0x228bfd4,0x228bfe0,0x228bff8,0x228c010,0x228c028,0x228c040]
    refs += list(range(0x228c054,0x228e070,16))
    refs += [0x2294ee4,*range(0x2294ef0,0x2294f69,24),0x229620c,*range(0x2296218,0x2296291,24)]
    refs += list(range(0x22a4ff4,0x22a5150,4))
    assert len(refs)==len(set(refs))==625
    assert all(LO<=U(b,v-M)<HI for v in refs)
    for i,x in enumerate(range(0x228c054,0x228e070,16)):
        assert U(b,x-M)==0x228e070+i*0x28
    # Runtime pointer list includes only typed record slots and the actual page table.
    # Similar-looking words in compressed byte streams must never be changed.
    slot_offsets = tuple(v-LO for v in refs)
    encoded = bytearray(block)
    for slot in slot_offsets:
        assert slot % 4 == 0 and 0 <= slot <= len(encoded)-4
        W(encoded, slot, U(block,slot)-LO)
    payload=bytes(encoded)+b''.join(struct.pack('<I',slot) for slot in slot_offsets)
    # Rebase into two simulated heap placements; inverse relocation must restore blob bytes.
    for fake_base in (0x02300000,0x02331000):
        temp=bytearray(encoded)
        for x in refs: W(temp,x-LO,U(encoded,x-LO)+fake_base)
        for x in refs: W(temp,x-LO,U(temp,x-LO)-fake_base+LO)
        assert bytes(temp)==block
    return CatalogPayload(block, tuple(refs), payload)

def detach_roots(resident):
    # Publish these only after the entire payload has been validated.
    roots = []
    for slot in ROOT_SLOTS:
        target = U(resident, slot-M)
        assert LO <= target < HI
        roots.append((slot, target-LO))
        W(resident, slot-M, 0)
    return tuple(roots)

