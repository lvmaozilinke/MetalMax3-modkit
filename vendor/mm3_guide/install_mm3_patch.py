#!/usr/bin/env python3
"""Install the MM3 CN815 book + ordinary-A empty bubble into a NEW ROM.

Offline, explicit compatibility profile, no emulator or save-file access.
Nothing is written until the complete candidate has passed readback checks.
"""
from pathlib import Path
import argparse
import hashlib
import json
import os
import struct
import sys

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'vendor'))
try:
    import ndspy.rom
    import ndspy.code
    import ndspy.codeCompression
    from ndspy._common import crc16
except ImportError as error:
    raise SystemExit('缺少随包ndspy依赖，请完整解压补丁包后再运行。') from error
import portable_resources as resources
from portable_resources import require,sha


def read_profile():
    path=HERE/'profile_manifest.json'
    profile=json.loads(path.read_text(encoding='utf-8-sig'))
    require(profile.get('schema')==1 and profile.get('profile_id')=='mm3_cn_815_catalog_v1','不支持的profile格式。')
    assets={}
    for name,row in profile['assets'].items():
        location=(HERE/row['path']).resolve()
        require(HERE in location.parents,'补丁资产路径越界。')
        blob=location.read_bytes()
        require(len(blob)==row['bytes'] and sha(blob)==row['sha256'],'补丁资产损坏：'+name)
        assets[name]=blob
    return profile,assets,sha(path.read_bytes())


def filenames(rom):
    return [rom.filenames.filenameOf(i) for i in range(len(rom.files))]


def resource_files(rom):
    return {name:rom.files[i] for i,name in enumerate(filenames(rom)) if name is not None}


def match_engine(rom,code,profile):
    e=profile['engine']
    require(len(code.sections)==3,'检测到已安装图鉴、额外驻留段或不兼容的ARM9；请使用未安装图鉴的ROM。')
    main,itcm,dtcm=code.sections
    require((main.ramAddress,len(main.data),main.bssSize)==(e['main_address'],e['main_bytes'],0),'ARM9主段版本不兼容。')
    require(code.codeSettingsOffs==e['code_settings_offset'],'SDK设置位置不兼容。')
    require((itcm.ramAddress,itcm.bssSize)==(e['itcm_address'],0),'ITCM地址或BSS不兼容。')
    require((dtcm.ramAddress,len(dtcm.data),dtcm.bssSize)==(e['dtcm_address'],e['dtcm_bytes'],e['dtcm_BSS'])
            and sha(dtcm.data)==e['dtcm_sha256'],'DTCM版本不兼容。')
    require(sha(rom.arm9OverlayTable)==e['overlay_table_sha256'],'覆盖模块表不兼容。')
    overlays=rom.loadArm9Overlays()
    require(overlays and max(o.ramAddress+o.ramSize+o.bssSize for o in overlays.values())==e['resident_address'],'Overlay与图鉴驻留地址不兼容。')
    movement=None
    for variant in e['movement_variants']:
        if len(itcm.data)!=variant['itcm_bytes']:
            continue
        if struct.unpack_from('<I',main.data,e['arena_itcm_address']-main.ramAddress)[0]!=variant['arena_itcm_before']:
            continue
        if not all(bytes(main.data[int(a)-main.ramAddress:int(a)-main.ramAddress+4]).hex()==blob
                   for a,blob in variant['sites'].items()):
            continue
        expected=e['original_itcm_sha256'] if variant['itcm_bytes']==e['original_itcm_bytes'] else e['diagonal_itcm_sha256']
        if sha(itcm.data)==expected:
            movement=variant['id'];break
    require(movement is not None,'ITCM或移动代码已改变；此profile仅支持原四向/既有259斜向底本。')
    require(struct.unpack_from('<I',main.data,e['arena_main_address']-main.ramAddress)[0]==e['arena_main_before'],
            '主Arena已被其它补丁占用，或已安装图鉴。')
    for row in profile['hooks']:
        at=row['address']-main.ramAddress;old=bytes.fromhex(row['before'])
        actual=bytes(main.data[at:at+len(old)])
        require(actual==old,'原生钩子不匹配/重复或部分补丁：%08X，预期%s，实际%s。'%(row['address'],old.hex(),actual.hex()))
    normalized=bytearray(main.data)
    for at,n in e['main_normalize_spans']:
        normalized[at:at+n]=bytes(n)
    require(sha(normalized)==e['normalized_main_sha256'],'ARM9引擎或内嵌资料不同，此汉化版本需另适配。')
    return movement


def check_source(raw,profile):
    require(len(raw)==profile['ROM_capacity'],'ROM必须为64MiB。裁剪版请先使用完整同底本ROM。')
    require(raw[12:16]==profile['game_code'].encode('ascii'),'卡带ID不匹配：本包仅用于重装机兵3汉化底本。')
    require(crc16(raw[:0x15e])==struct.unpack_from('<H',raw,0x15e)[0],'输入ROM头CRC不正确。')
    rom=ndspy.rom.NintendoDSRom(raw)
    require(len(rom.files)==profile['NitroFS_files'] and filenames(rom)==profile['filenames'],'NitroFS文件数量或ID/路径不兼容。')
    require(rom.arm9RamAddress==0x02000000 and rom.arm9EntryAddress==0x02000800,'ARM9入口或RAM地址不兼容。')
    require(struct.unpack_from('<I',raw,0x20)[0]==0x4000,'ARM9物理起点不兼容。')
    code=rom.loadArm9();movement=match_engine(rom,code,profile);files=resource_files(rom)
    for path,digest in profile['required_files'].items():
        require(sha(files[path])==digest,'资料/字体底本不兼容：'+path+'。异版汉化或改数值需另适配。')
    for path,required in profile['required_pak_members'].items():
        members=resources.pak_members(files[path])
        for name,digest in required.items():
            require(name in members and sha(members[name])==digest,'字体/资料成员不兼容：'+path+'/'+name)
    for path,required in profile['required_models'].items():
        members=resources.pak_members(files[path])
        require({n for n in members if n.endswith('.MOG')}==set(required),'模型目录不同：'+path)
        for name,digest in required.items():
            require(sha(members[name])==digest,'模型已更改，需要重新适配图鉴：'+path+'/'+name)
    menu=resources.pak_members(files['Menu/pack_data.pak'])
    require(not set(profile['new_menu_members'])&menu.keys(),'已有图鉴PIC资源，检测到重复/部分补丁。')
    root=resources.pak_members(files['pack_data.pak'])
    start,count=struct.unpack_from('<HH',root['SWINTBLB.STH'],280*4)
    require(count==9,'主菜单帮助窗口已安装或不兼容。')
    cmap=resources.nftr_map(files['LC12.NFTR'])
    require(all(cmap.get(cp,65535)==65535 for cp in [*range(0xf100,0xf108),0xf200]),'图鉴PUA字位已占用，检测到部分补丁。')
    rsa=struct.unpack_from('<I',raw,0x1000)[0]
    require(rsa>=0x4000 and rsa+0x88<=len(raw),'原RSA块位置不兼容。')
    require(bytes(rom.rsaSignature)==raw[rsa:rsa+0x88],'RSA块解析不一致。')
    require(len(rom.iconBanner)>0,'卡带banner缺失。')
    return rom,code,{'profile':profile['profile_id'],'input_sha256':sha(raw),'movement_preserved':movement,
                    'functional_hooks_checked':len(profile['hooks']),'NitroFS_files':len(rom.files),
                    'matching_data_and_fonts':True,'matching_original_MOGs':True}


def make_resources(rom,profile,assets):
    files=resource_files(rom);beforefont=files['LC12.NFTR']
    glyphs=json.loads(assets['ui_glyphs.json'].decode('utf8'))
    additions={int(cp):(bytes.fromhex(v['cell']),bytes.fromhex(v['metrics'])) for cp,v in glyphs.items()}
    font=resources.append_nftr_glyphs(beforefont,{cp:v for cp,v in additions.items() if cp!=0xf200})
    font=resources.append_nftr_glyphs(font,{0xf200:additions[0xf200]})
    root,window=resources.patch_main_menu_window(files['pack_data.pak'])
    menu=resources.rebuild_pak(files['Menu/pack_data.pak'],additions={n:assets[n] for n in profile['new_menu_members']})
    result={'LC12.NFTR':font,'pack_data.pak':root,'Menu/pack_data.pak':menu}
    require(set(result)==set(profile['allowed_changed_NitroFS_paths']),'Unexpected changed-file set')
    # Independently compare each old member and all target-local IDs.
    for path in ('pack_data.pak','Menu/pack_data.pak'):
        old=resources.pak_members(files[path]);new=resources.pak_members(result[path])
        modified={'SWINTBLB.STH','SWINTBLB.STW'} if path=='pack_data.pak' else set()
        newnames=set(profile['new_menu_members']) if path.startswith('Menu/') else set()
        require(set(new)==set(old)|newnames,'Unlisted PAK member additions')
        require({n for n in old if old[n]!=new[n]}==modified,'Unlisted target PAK changes')
        bi=resources.pak_index(files[path]);ai=resources.pak_index(result[path]);bf=struct.unpack_from('<H',files[path],2)[0];af=struct.unpack_from('<H',result[path],2)[0]
        require(all((bi[n][0]-bf)//8==(ai[n][0]-af)//8 for n in old),'Original local PAK IDs changed')
    return result,window


def make_arm9(code,profile,assets):
    e=profile['engine'];main,itcm,dtcm=code.sections
    main.data=bytearray(main.data);old_itcm=bytes(itcm.data)
    for row in profile['hooks']:
        at=row['address']-main.ramAddress;old=bytes.fromhex(row['before']);new=bytes.fromhex(row['after'])
        require(len(old)==len(new) and bytes(main.data[at:at+len(old)])==old,'Hook changed after preflight')
        main.data[at:at+len(new)]=new
    struct.pack_into('<I',main.data,e['arena_main_address']-main.ramAddress,e['arena_main_after'])
    struct.pack_into('<I',main.data,e['arena_itcm_address']-main.ramAddress,e['arena_itcm_after'])
    tail_at=e['help_itcm_address']-itcm.ramAddress
    require(len(old_itcm)<=tail_at,'Existing ITCM overlaps Help module')
    itcm.data=old_itcm+bytes(tail_at-len(old_itcm))+assets['help_itcm.bin']
    require(itcm.ramAddress+len(itcm.data)==e['help_itcm_end'],'Help ITCM end mismatch')
    code.sections.append(ndspy.code.MainCodeFile.Section(assets['resident815.bin'],e['resident_address'],0,implicit=False))
    greedy=bytes(code.save(compress=True))
    # The SDK explicitly records compressedStaticEnd. Compare decoded logical
    # programs, rather than assuming two physical BLZ encodings are equal.
    from blz import encode_arm9
    lazy,compression=encode_arm9(code)
    packed=min((greedy,bytes(lazy)),key=len)
    actual=ndspy.code.MainCodeFile(packed,0x02000000)
    require(len(actual.sections)==4,'ARM9 copy-table rebuild lost resident section')
    for index in (1,2,3):
        a,b=actual.sections[index],code.sections[index]
        require((a.ramAddress,a.bssSize,bytes(a.data))==(b.ramAddress,b.bssSize,bytes(b.data)),'ARM9 section readback mismatch')
    logical=bytearray(code.save(compress=False));decoded=bytearray(ndspy.codeCompression.decompress(packed))
    require(len(logical)==len(decoded),'BLZ decompressed length mismatch')
    cs=code.codeSettingsOffs
    struct.pack_into('<I',logical,cs+20,0);struct.pack_into('<I',decoded,cs+20,0)
    require(logical==decoded,'BLZ did not preserve logical ARM9 bytes')
    require(struct.unpack_from('<I',ndspy.codeCompression.decompress(packed),cs+20)[0]==0x02000000+len(packed),'SDK compressed end mismatch')
    return packed,{'greedy_bytes':len(greedy),'lazy_bytes':len(lazy),'selected_bytes':len(packed),
                   'logical_decompression_exact':True,'resident_bytes':len(assets['resident815.bin'])}


def pack_rom(raw,rom,arm9,replacements):
    """Explicit region layout. Keep header/secure-prefix and RSA physical block.

    Every file ID, FNT byte, ARM7, overlay-table byte, banner, RAM/entry field
    and unrelated header field is copied from the target itself.
    """
    out=bytearray(b'\xff'*len(raw));out[:0x4000]=raw[:0x4000]
    rsa=struct.unpack_from('<I',raw,0x1000)[0];signature=raw[rsa:rsa+0x88]
    out[rsa:rsa+0x88]=signature
    free=[(0x4000,rsa),(rsa+0x88,len(raw))]
    oldfnt,nfnt=struct.unpack_from('<II',raw,0x40);fnt=raw[oldfnt:oldfnt+nfnt]
    oldfat,nfat=struct.unpack_from('<II',raw,0x48)
    require(nfat==len(rom.files)*8,'FAT length mismatch')
    cursor=0x4000;placements=[]
    def place(label,value,fixed=None):
        nonlocal cursor,free
        value=bytes(value);selected=None
        for index,(lo,hi) in enumerate(free):
            start=((lo+511)&~511) if fixed is None else fixed
            if lo<=start and start+len(value)<=hi:
                selected=(index,lo,hi,start);break
        require(selected is not None,'补丁后资料无法放入64MiB；未写出ROM，需要此布局另适配。')
        index,lo,hi,start=selected;end=start+len(value)
        free[index:index+1]=([(lo,start)] if lo<start else [])+([(end,hi)] if end<hi else [])
        out[start:end]=value;cursor=max(cursor,end)
        placements.append({'region':label,'start':start,'bytes':len(value),'sha256':sha(value)})
        return start
    arm9_start=place('ARM9+post',bytes(arm9)+bytes(rom.arm9PostData),fixed=0x4000)
    arm7_start=place('ARM7',rom.arm7);fnt_start=place('FNT',fnt);fat_start=place('FAT',bytes(nfat))
    y9_start=place('Y9',rom.arm9OverlayTable) if rom.arm9OverlayTable else 0
    y7_start=place('Y7',rom.arm7OverlayTable) if rom.arm7OverlayTable else 0
    banner_start=place('banner',rom.iconBanner)
    values={fid:replacements.get(rom.filenames.filenameOf(fid),payload) for fid,payload in enumerate(rom.files)}
    # Place large files first so a large late PAK cannot strand free space
    # on both sides of the fixed RSA block. FAT IDs remain unchanged.
    for fid in sorted(values,key=lambda i:(-len(values[i]),i)):
        value=values[fid]
        start=place('file_%03d'%fid,value)
        struct.pack_into('<II',out,fat_start+fid*8,start,start+len(value))
    used=max(cursor,rsa+0x88);require(used<=len(raw),'Used ROM size overflow')
    fields={0x20:arm9_start,0x2c:len(arm9),0x30:arm7_start,0x40:fnt_start,0x48:fat_start,
            0x50:y9_start,0x58:y7_start,0x68:banner_start,0x80:used}
    for at,value in fields.items():
        struct.pack_into('<I',out,at,value)
    struct.pack_into('<H',out,0x15e,crc16(out[:0x15e]))
    return bytes(out),{'placements':placements,'used_bytes':used,'RSA_original_offset':rsa,
                       'header_changed_fields':[hex(at) for at in fields]+['0x15e'],
                       'FNT_payload_exact':True,'all_file_IDs_preserved':True}


def verify_result(raw,result,original,profile,assets,replacements):
    final=ndspy.rom.NintendoDSRom(result);e=profile['engine'];old=original.loadArm9();new=final.loadArm9()
    require(len(result)==len(raw)==67108864,'Output capacity mismatch')
    require(len(final.files)==len(original.files)==183 and filenames(final)==filenames(original),'Original filenames/IDs changed')
    changed={original.filenames.filenameOf(i) for i in range(183) if original.files[i]!=final.files[i]}
    require(changed==set(replacements),'Output has unlisted NitroFS changes')
    for fid,payload in enumerate(original.files):
        name=original.filenames.filenameOf(fid)
        require(final.files[fid]==replacements.get(name,payload),'Original target file was not retained')
    for attr in ('arm7','arm9PostData','arm9OverlayTable','arm7OverlayTable','iconBanner','rsaSignature',
                 'arm9RamAddress','arm9EntryAddress','arm7RamAddress','arm7EntryAddress','secureAreaChecksum'):
        require(getattr(final,attr)==getattr(original,attr),'Unlisted target metadata/payload changed: '+attr)
    oldfnt,nfnt=struct.unpack_from('<II',raw,0x40);newfnt=struct.unpack_from('<I',result,0x40)[0]
    require(raw[oldfnt:oldfnt+nfnt]==result[newfnt:newfnt+nfnt],'FNT payload changed')
    allowedheader=set()
    for at in (0x20,0x2c,0x30,0x40,0x48,0x50,0x58,0x68,0x80):
        allowedheader.update(range(at,at+4))
    allowedheader.update((0x15e,0x15f))
    require(all(i in allowedheader or a==b for i,(a,b) in enumerate(zip(raw[:0x4000],result[:0x4000]))),'Unlisted header/prefix change')
    rsa=struct.unpack_from('<I',raw,0x1000)[0]
    require(result[rsa:rsa+0x88]==raw[rsa:rsa+0x88] and result[0x1000:0x1004]==raw[0x1000:0x1004],'Original RSA block/pointer changed')
    require(crc16(result[:0x15e])==struct.unpack_from('<H',result,0x15e)[0],'Output header CRC mismatch')
    require(len(new.sections)==4,'Resident section missing')
    require(bytes(new.sections[1].data[:len(old.sections[1].data)])==bytes(old.sections[1].data),'Original ITCM prefix was changed')
    tail_at=e['help_itcm_address']-e['itcm_address']
    require(bytes(new.sections[1].data[len(old.sections[1].data):tail_at])==bytes(tail_at-len(old.sections[1].data)),
            'The unused ITCM gap contains unrelated code')
    require(bytes(new.sections[1].data[tail_at:])==assets['help_itcm.bin'],'Help ITCM payload mismatch')
    require((new.sections[2].ramAddress,new.sections[2].bssSize,bytes(new.sections[2].data))==
            (old.sections[2].ramAddress,old.sections[2].bssSize,bytes(old.sections[2].data)),'Original DTCM changed')
    require((new.sections[3].ramAddress,new.sections[3].bssSize,bytes(new.sections[3].data))==
            (e['resident_address'],0,assets['resident815.bin']),'Resident bytes/address mismatch')
    expected=bytearray(old.sections[0].data);allowed=set()
    for row in profile['hooks']:
        at=row['address']-e['main_address'];blob=bytes.fromhex(row['after'])
        expected[at:at+len(blob)]=blob;allowed.update(range(at,at+len(blob)))
    for address,value in ((e['arena_main_address'],e['arena_main_after']),(e['arena_itcm_address'],e['arena_itcm_after'])):
        at=address-e['main_address'];struct.pack_into('<I',expected,at,value);allowed.update(range(at,at+4))
    cs=old.codeSettingsOffs;sdk=set(range(cs,cs+12))|set(range(cs+20,cs+24))
    require(len(expected)==len(new.sections[0].data),'Main section resized')
    require(all(i in sdk or a==b for i,(a,b) in enumerate(zip(expected,new.sections[0].data))),'Unlisted native-code change')
    require(bytes(old.sections[0].data[cs+12:cs+20])==bytes(new.sections[0].data[cs+12:cs+20]),'Static BSS bounds changed')
    decoded=ndspy.codeCompression.decompress(final.arm9)
    require(struct.unpack_from('<I',decoded,cs+20)[0]==0x02000000+len(final.arm9),'SDK compressed-end pointer mismatch')
    return {'passed':True,'changed_files':sorted(changed),'unchanged_file_payloads':180,
            'functional_hooks_exact':16,'native_main_outside_hooks_arenas_SDK_exact':True,
            'original_ITCM_prefix_and_DTCM_exact':True,'resident_and_help_tail_exact':True,
            'target_ARM7_overlays_FNT_banner_RSA_exact':True,'header_CRC_verified':True,
            'logical_ARM9_decompression_verified':True,'emulator_screen_tested':False}


def build(raw,profile,assets):
    rom,code,check=check_source(raw,profile)
    replacements,window=make_resources(rom,profile,assets)
    packed,compression=make_arm9(code,profile,assets)
    result,layout=pack_rom(raw,rom,packed,replacements)
    verification=verify_result(raw,result,rom,profile,assets,replacements)
    return result,{'input':check,'compression':compression,'window':window,'layout':layout,'verification':verification}


def publish_new(path,blob):
    require(not path.exists(),'输出已存在，不会覆盖：'+str(path))
    pending=path.with_name(path.name+'.partial')
    require(not pending.exists(),'临时输出已存在，请检查后移走：'+str(pending))
    with pending.open('xb') as stream:
        stream.write(blob);stream.flush();os.fsync(stream.fileno())
    require(sha(pending.read_bytes())==sha(blob),'写盘后SHA验证失败。')
    # Windows rename refuses an existing destination; POSIX link also gives
    # atomic no-clobber publication. All candidate bytes were verified first.
    if os.name=='nt':
        os.rename(str(pending),str(path))
    else:
        os.link(str(pending),str(path));pending.unlink()


def main(argv=None):
    parser=argparse.ArgumentParser(description='为同底本汉化三代ROM安装815图鉴与普通A空查气泡；保留输入ROM。')
    parser.add_argument('input',type=Path,help='未安装图鉴的汉化三代.nds')
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check',action='store_true',help='只读兼容检查，不写ROM或记录')
    mode.add_argument('--output',type=Path,help='新的输出.nds路径；拒绝覆盖')
    args=parser.parse_args(argv)
    if hasattr(sys.stdout,'reconfigure'):
        sys.stdout.reconfigure(encoding='utf8')
    profile,assets,profileSHA=read_profile();source=args.input.expanduser().resolve()
    require(source.is_file() and source.suffix.lower()=='.nds','输入必须是现有.nds文件。')
    raw=source.read_bytes();originalSHA=sha(raw)
    if args.check:
        rom,_,report=check_source(raw,profile)
        make_resources(rom,profile,assets)
        print(json.dumps(dict(report,passed=True,mode='check_only',input=str(source),writes_performed=False),ensure_ascii=False,indent=2))
        return 0
    output=args.output.expanduser().resolve();record=output.with_suffix(output.suffix+'.patch.json')
    require(output!=source,'输出不能与输入相同。')
    require(output.suffix.lower()=='.nds','输出路径必须以.nds结尾。')
    require(not output.exists() and not record.exists(),'输出ROM或交付记录已存在，不会覆盖。')
    result,report=build(raw,profile,assets)
    require(sha(source.read_bytes())==originalSHA,'输入在构建期间改变，已停止写出。')
    report.update(schema=1,patch='mm3_cn_815_catalog_v1',input_path=str(source),input_sha256=originalSHA,
                  output_path=str(output),output_sha256=sha(result),output_bytes=len(result),profile_sha256=profileSHA,
                  source_ROM_unchanged=True,saves_or_emulator_accessed=False,
                  scope='图鉴815与普通A空查；未添加联机、斜向移动、贴墙或汉化图片补丁。')
    output.parent.mkdir(parents=True,exist_ok=True)
    publish_new(output,result)
    publish_new(record,(json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode('utf8'))
    require(sha(output.read_bytes())==report['output_sha256'],'最终输出回读失败。')
    print(json.dumps({'passed':True,'output':str(output),'sha256':report['output_sha256'],
                      'bytes':len(result),'record':str(record),'input_unchanged':True},ensure_ascii=False,indent=2))
    return 0


if __name__=='__main__':
    try:
        raise SystemExit(main())
    except (ValueError,OSError,KeyError,IndexError,struct.error) as error:
        print('安装停止：'+str(error),file=sys.stderr)
        raise SystemExit(2)
