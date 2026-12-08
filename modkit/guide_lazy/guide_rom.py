"""Pack and validate the resulting ARM9 and NitroFS without writing in place."""
import struct
from .guide_layout import U, W

def write_arm9(dest, rom, code, allow_growth=False):
    arm9=bytes(code.save(compress=True))
    arm9_pos=U(dest,0x20)
    new_arm9=arm9+bytes(rom.arm9PostData)
    if len(arm9) > len(rom.arm9):
        # An upgraded ROM may still have space before its next indexed section.
        fat, fat_size = U(dest,0x48), U(dest,0x4c)
        starts = [U(dest,at) for at in (0x30,0x40,0x48,0x50,0x58,0x68,0x80,0x160)]
        starts.extend(U(dest,at) for at in range(fat,fat+fat_size,8))
        limit = min(at for at in (*starts,len(dest)) if at > arm9_pos)
        if not allow_growth or arm9_pos+len(new_arm9) > limit:
            raise ValueError("重打包的 ARM9 超出原有空间，未输出 ROM。")
    dest[arm9_pos:arm9_pos+len(new_arm9)]=new_arm9
    W(dest,0x2c,len(arm9))


def pack_rom(source, rom, code, itcm, res, named_payloads, fid, ndspy, crc16):
    from ndspy.fnt import Folder
    from ndspy import fnt
    dest=bytearray(source)
    write_arm9(dest, rom, code)
    old_fat=U(source,0x48); old_len=U(source,0x4c)
    assert old_len==fid*8
    rom.filenames.folders.append(('MM3Guide',Folder(files=[name for name,_ in named_payloads],firstID=fid)))
    def append(data):
        dest.extend(bytes((-len(dest))%4))
        at=len(dest)
        dest.extend(data)
        return at
    records=[]
    for _,payload in named_payloads:
        data_pos=append(payload)
        records.append(struct.pack('<II',data_pos,data_pos+len(payload)))
    new_fnt=fnt.save(rom.filenames); fnt_pos=append(new_fnt)
    fat=source[old_fat:old_fat+old_len]+b''.join(records)
    fat_pos=append(fat)
    new_rsa=append(bytes(rom.rsaSignature))
    for pos,value in [(0x40,fnt_pos),(0x44,len(new_fnt)),(0x48,fat_pos),(0x4c,len(fat)),(0x80,new_rsa)]:
        W(dest,pos,value)
    struct.pack_into('<H',dest,0x15e,crc16(dest[:0x15e]))
    r=ndspy.rom.NintendoDSRom(bytes(dest)); final=r.loadArm9()
    assert len(final.sections)==4 and bytes(final.sections[3].data)==res.data
    assert bytes(final.sections[1].data)==bytes(itcm.data)
    for i,(name,payload) in enumerate(named_payloads,fid):
        assert r.filenames.idOf('MM3Guide/'+name)==i and r.files[i]==payload
    assert all(r.filenames.filenameOf(i)==rom.filenames.filenameOf(i) and r.files[i]==rom.files[i] for i in range(fid))
    assert all(getattr(r,k)==getattr(rom,k) for k in ('arm7','arm9PostData','arm9OverlayTable','arm7OverlayTable','iconBanner','rsaSignature'))
    return bytes(dest)

