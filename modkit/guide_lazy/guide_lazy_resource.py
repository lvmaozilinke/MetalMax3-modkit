"""Split manifest for the Help navigation and 87 independently readable text pages."""
from dataclasses import dataclass
import struct
from .guide_layout import LO, U, W

PREFIX=0xaa00
PAGE_TABLE=0x19064
PAGE_COUNT=87
PAGE_SIZE=2048
NAV_ROWS=8*24
TITLE_ID=0x8002ab6a
OBSERVED_ROW_IDS=(0x800145c2,0x8001f7a6,0x80028b68,0x800290a8,0x80029382,0x8002a498,0x8002a8e6,0x8002ab60)

@dataclass(frozen=True)
class Split:
    navigation_rows: bytes
    navigation_strings: dict[int,bytes]
    metadata: bytes
    reloc_count: int
    pages: tuple[bytes,...]

def lz10(data):
    if U(data,0)!=0x80010:
        raise ValueError('Expected one 2048-byte LZ10 page')
    i=4; dst=bytearray()
    while len(dst)<PAGE_SIZE:
        flags=data[i]; i+=1
        for k in range(7,-1,-1):
            if len(dst)==PAGE_SIZE: break
            if flags>>k&1:
                x,y=data[i:i+2];i+=2
                count=(x>>4)+3; dist=((x&15)<<8)+y+1
                if dist>len(dst) or len(dst)+count>PAGE_SIZE:
                    raise ValueError('Invalid back reference in source page')
                for _ in range(count): dst.append(dst[-dist])
            else:
                dst.append(data[i]);i+=1
    return bytes(dst)

def make_split(catalog):
    # catalog.blob is the canonical unrelocated block, with absolute source addresses.
    blob=catalog.blob
    offsets=tuple(U(blob,PAGE_TABLE+i*4)-LO for i in range(PAGE_COUNT))
    assert offsets[0]==PREFIX and offsets==tuple(sorted(set(offsets))) and offsets[-1]<PAGE_TABLE
    pages=tuple(lz10(blob[a:b]) for a,b in zip(offsets,offsets[1:]+(PAGE_TABLE,)))
    meta=bytearray(blob[:PREFIX]); nav=bytearray(blob[:NAV_ROWS])
    records=[]
    for absolute in catalog.records:
        slot=absolute-LO; target=U(blob,slot)-LO
        if slot<PREFIX:
            assert slot%4==0 and 0<=target<PREFIX
            records.append(slot);W(meta,slot,target)
            if slot<NAV_ROWS:W(nav,slot,0)
        else:
            assert PAGE_TABLE<=slot<PAGE_TABLE+PAGE_COUNT*4 and target in offsets
    assert len(records)==538
    assert tuple(U(nav,i*24) for i in range(8))==OBSERVED_ROW_IDS
    strings={}
    for key in (TITLE_ID,*OBSERVED_ROW_IDS):
        i=(key&0x7fffffff)>>11;j=key&0x7ff
        assert j%2==0
        page=pages[i]
        end=next(n for n in range(j,PAGE_SIZE-1,2) if page[n:n+2]==b'\0\0')
        strings[key]=page[j:end+2]
    meta.extend(struct.pack('<538I',*records))
    assert len(meta)==45672
    return Split(bytes(nav),strings,bytes(meta),len(records),pages)