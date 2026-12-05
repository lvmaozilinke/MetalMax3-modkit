"""Development-only ARM Thumb assembler for the shipped Help runtime."""
from pathlib import Path
import struct
from keystone import Ks,KS_ARCH_ARM,KS_MODE_THUMB,KS_MODE_LITTLE_ENDIAN
from .guide_lazy_resource import PREFIX, PAGE_SIZE

def emit_bytes(data):
    return '\n'.join('.byte '+','.join(str(x) for x in data[i:i+16]) for i in range(0,len(data),16))

def assemble(entry,alloc,fid,split):
    s=(Path(__file__).with_name('guide_lazy_runtime.S')).read_text()
    patch={
        'ALLOC':str(alloc|1),'CORE_ID':str(0x7fff0000|fid),
        'PAGE_START_MINUS_ONE':str(0x7fff0000|fid),
        'PREFIX':str(PREFIX),'META_SIZE':str(len(split.metadata)),
        'REFS':str(split.reloc_count),'ALLOCATION':str(len(split.metadata)+12+2*PAGE_SIZE),
        'NAV_ROWS':emit_bytes(split.navigation_rows),
        'NAV_PAIRS':'\n'.join(f'.word {k},nav_s{i}' for i,k in enumerate(split.navigation_strings)),
        'NAV_TEXT':'\n'.join(f'.align 1\nnav_s{i}:\n{emit_bytes(text)}' for i,text in enumerate(split.navigation_strings.values())),
    }
    for k,v in patch.items():
        s=s.replace('@'+k+'@',v)
    assert '@' not in s
    ks=Ks(KS_ARCH_ARM,KS_MODE_THUMB|KS_MODE_LITTLE_ENDIAN)
    enc=bytes(ks.asm(s,addr=entry)[0])
    pos=enc.index(struct.pack('<I',0x4c415a59))
    keys=('enter','pick','text','io','state','nav','core')
    symbols=dict(zip(keys,struct.unpack_from('<7I',enc,pos+4)))
    assert symbols['enter']==entry+1 and all(entry<=x<entry+len(enc) for x in symbols.values()),symbols
    return enc,symbols