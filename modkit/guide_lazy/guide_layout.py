"""Validated memory layout of the CN815 guide engine."""
import struct

M, LO, HI, OLDEND = 0x2284380, 0x228bf90, 0x22a5160, 0x22af860
SNAPSHOT = OLDEND - 1024
CUT = HI - LO
SNAP_PAD = (-(SNAPSHOT - CUT)) & 31

def U(buffer, offset):
    return struct.unpack_from('<I', buffer, offset)[0]

def H(buffer, offset):
    return struct.unpack_from('<H', buffer, offset)[0]

def W(buffer, offset, value):
    struct.pack_into('<I', buffer, offset, value)

def branch(data,o,a):
    h,n=struct.unpack_from('<HH',data,o)
    if h>>11!=30 or n>>11 not in (29,31): return None
    d=((h&2047)<<12)|((n&2047)<<1)
    if d&0x400000: d-=0x800000
    t=a+d+4
    return (t&~3,True) if n>>11==29 else (t,False)
def link(data,o,a,t,x=False):
    d=t-((a+4)&(~3 if x else -1))
    assert not d&1 and -0x400000<=d<0x400000
    struct.pack_into('<HH',data,o,0xf000|((d>>12)&2047),(0xe800 if x else 0xf800)|((d>>1)&2047))
    assert branch(data,o,a)==(t,x)
def slide(v):
    if not HI<=v<OLDEND: return v
    return v-CUT+(SNAP_PAD if v>=SNAPSHOT else 0)
