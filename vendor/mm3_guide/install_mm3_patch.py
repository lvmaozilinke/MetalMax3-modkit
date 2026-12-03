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
from portable_resources import require,sha,matches


# --- 图鉴 OAM 生命周期热修 -------------------------------------------
# 第三方 815 图鉴在重开剧情 OBJ 时，帮助菜单残留的副屏 OAM 数字行
# (slot22..116, tile 0x40..0x49) 会叠进图鉴，表现为 HP/LV/SP/战车装甲
# 数字串。这里在 resident 未使用代码区安装 save/hide/restore 包装器，
# 进出图鉴时只保存/隐藏这些数字行，保留 slot0..21 与 117..127 的名字、
# 光标与菜单槽位。磁盘资产保持不动，只在内存安装前应用这段已验证字节码。
_RESIDENT_BASE = 0x02284380
_CATALOG_OAM_SNAPSHOT = 0x022AF460
_CATALOG_OAM_HOTFIX = (
    (0x78DC, 'faf700fa', '22f050fe'),   # init hook -> wrapper
    (0x7AF2, 'faf785f9', '22f055fd'),   # cleanup hook -> wrapper
    (0x2A580, '00' * 20,
     '38b504460d4600f01bf820462946d7f7a7fb38bd'),  # init wrapper
    (0x2A5A0, '00' * 20,
     '38b504460d46d7f72bfc00f029f82046294638bd'),  # cleanup wrapper
    # hide slots 22..116 (95 entries): stale HUD digit rows only
    (0x2A5C0, '00' * 44,
     'f8b576f531f8074c074d5f2602273f022068616828606960278008340835013e'
     'f6d1f8bdb004000710f52a02'),
    # restore the exact eight bytes of those 95 entries
    (0x2A600, '00' * 40,
     'f8b576f511f8064c064d5f26206861682860696008340835013ef7d1f8bd00bf'
     '10f52a02b0040007'),
)

# 文字绘制器从 0x0620A000 写入，BG2 地图从字块 0x100 取字。
# 4bpp 字块各占 32 字节，因此 BG2 字块基址应为 0x06208000。
# 原基址 0x0620C000 跳过了前 0x4000 字节，即 128 像素高的文字。
_CATALOG_TILE_BASE_FIX = (
    (0x1F20, '0c22', '0822'),  # 切换分类时设 BG2CNT = 0x0008
    (0x20EE, 'c046c046c046', '224808218181'),  # 初始化时设同一个 BG2CNT
)

# BG3 的提示图案原写到 0x0620C000，覆盖 BG2 文字的第 64 至 71 像素行。
# 将图案移到 0x06210000，同时移动图案显存的备份和还原地址。
_CATALOG_GRAPHICS_FIX = (
    (0x217C, '0d010000', '11010000'),  # BG3 字块基址 4
    (0x21BC, '00c02006', '00002106'),
    (0x2204, '00c02006', '00002106'),
) + tuple(
    (0x2320 + tile * 36,
     struct.pack('<I', 0x0620C000 + tile * 32).hex(),
     struct.pack('<I', 0x06210000 + tile * 32).hex())
    for tile in range(34)
)

# 进入时保存被图鉴文字占用的 0x6000 字节，返回帮助菜单和最终退出时还原。
# 备份接在原有 0x1300 字节的背景与调色板快照后。
_CATALOG_TEXT_VRAM_FIX = (
    (0x1D5C, '00130000', '00730000'),
    (0x1D3C, 'f3f5eef8', '28f080fc'),
    (0x1E52, 'a0f589fd', '28f015fc'),
    (0x2060, '00f0bef8', '28f02efb'),  # 返回帮助菜单时原有的 BG3 图案恢复
    (0x2A640, '00' * 40,
     '10b5044804496918044a054b9847054b984710bd00a020060013000000600000609aff019d920702'),
    (0x2A680, '00' * 44,
     '10b504460449054aa018054a054b98472046054b984710bd00a020060013000000600000609aff01e96c0202'),
    (0x2A6C0, '00' * 44,
     '10b504460449054aa818054a054b98472046054b984710bd00a020060013000000600000609aff0161652802'),
)


# 预览 EZ123.MOG 等模型时，原生加载器会一直等待足够大的连续堆块。
# 图鉴无法释放地图正在使用的内存，因此先读取模型 CHNK 的解包大小，
# 按原生分配器的 32 字节单位（含块头）检查三个堆的空闲链表。
# 找不到连续块时返回 0，复用图鉴已有的无模型路径，保留条目文字。
_CATALOG_PREVIEW_HEAP_FIX = (
    (0x3DDE, 'a6f55ff9', '26f08ffc'),  # 模型加载调用 -> 预检包装器
    (0x2A700, '00' * 164,
     'f0b5abb004460d4616461f4601466846002214927ff5c2fa6846204901227ef571ff'
     '002815d0684600217ff5fffa299068467ff5c5fa299800280dd000f00ff8002809d0'
     '2046294632463b467ff5a8fc03e068467ff5b4fa00202bb0f0bd'
     '70b5441e6409023455f54eef05460c4903230a88002a07d0ca69002a04d05669'
     'a64206d2d268f8e72431013bf1d1002400e00124284655f540ef204670bd00b00f02d8861202'),
)


def patch_catalog_display(blob):
    """在内存里应用图鉴显示和模型预览修复。"""
    image=bytearray(blob)
    for offset,before_hex,after_hex in (
        _CATALOG_OAM_HOTFIX + _CATALOG_TILE_BASE_FIX
        + _CATALOG_GRAPHICS_FIX + _CATALOG_TEXT_VRAM_FIX + _CATALOG_PREVIEW_HEAP_FIX
    ):
        before=bytes.fromhex(before_hex);after=bytes.fromhex(after_hex)
        require(len(before)==len(after),'图鉴显示修复长度错误。')
        require(bytes(image[offset:offset+len(before)])==before,
                '图鉴显示修复位置不匹配：%08X。'%(_RESIDENT_BASE+offset))
        image[offset:offset+len(after)]=after
    return bytes(image)


def read_profile(profile_path=None):
    path=Path(profile_path).resolve() if profile_path else (HERE/'profile_manifest.json')
    profile=json.loads(path.read_text(encoding='utf-8-sig'))
    require(profile.get('schema')==1 and profile.get('profile_id')=='mm3_cn_815_catalog_v1','不支持的profile格式。')
    assets={}
    for name,row in profile['assets'].items():
        location=(HERE/row['path']).resolve()
        require(HERE in location.parents,'补丁资产路径越界。')
        blob=location.read_bytes()
        require(len(blob)==row['bytes'] and matches(sha(blob),row['sha256']),'补丁资产损坏：'+name)
        assets[name]=blob
    # 图鉴 OAM 数字行热修：磁盘 resident815.bin 不变，仅在内存安装
    engine=profile['engine']
    require(engine['resident_address']==_RESIDENT_BASE,'图鉴驻留基址不兼容。')
    require(_RESIDENT_BASE+len(assets['resident815.bin'])==_CATALOG_OAM_SNAPSHOT,
            '图鉴OAM快照起点与驻留段末端不一致。')
    require(engine['resident_BSS']==0x400,'图鉴OAM快照空间大小错误。')
    require(engine['arena_main_after']==_CATALOG_OAM_SNAPSHOT+engine['resident_BSS'],
            '图鉴OAM快照末端与主Arena起点不一致。')
    assets['resident815.bin']=patch_catalog_display(assets['resident815.bin'])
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
            and matches(sha(dtcm.data),e['dtcm_sha256']),'DTCM版本不兼容。')
    require(matches(sha(rom.arm9OverlayTable),e['overlay_table_sha256']),'覆盖模块表不兼容。')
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
        # 变体可自带 itcm_sha256（一键兼容注册的新底本变体，如 BGM mod 的
        # 18292 字节 ITCM）；没有该字段时沿用原来的二选一逻辑，向后兼容。
        expected=variant.get('itcm_sha256') or (
            e['original_itcm_sha256'] if variant['itcm_bytes']==e['original_itcm_bytes']
            else e['diagonal_itcm_sha256'])
        if matches(sha(itcm.data),expected):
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
    require(matches(sha(normalized),e['normalized_main_sha256']),'ARM9引擎或内嵌资料不同，此汉化版本需另适配。')
    return movement


def check_source(raw,profile):
    require(len(raw) in profile.get('allowed_ROM_capacities',[profile['ROM_capacity']]),
            'ROM容量不在此profile允许的列表中。裁剪版请先使用完整同底本ROM。')
    require(raw[12:16]==profile['game_code'].encode('ascii'),'卡带ID不匹配：本包仅用于重装机兵3汉化底本。')
    require(crc16(raw[:0x15e])==struct.unpack_from('<H',raw,0x15e)[0],'输入ROM头CRC不正确。')
    rom=ndspy.rom.NintendoDSRom(raw)
    if profile.get('strict_filenames',True):
        require(len(rom.files)==profile['NitroFS_files'] and filenames(rom)==profile['filenames'],
                'NitroFS文件数量或ID/路径不兼容。')
    else:
        require(len(rom.files) in profile.get('allowed_NitroFS_counts',[profile['NitroFS_files']]),
                'NitroFS文件数不兼容。')
        have={f for f in filenames(rom) if f is not None}
        missing=[f for f in profile['filenames'] if f is not None and f not in have]
        require(not missing,'缺少图鉴需要的NitroFS文件：'+str(missing[:5]))
    require(rom.arm9RamAddress==0x02000000 and rom.arm9EntryAddress==0x02000800,'ARM9入口或RAM地址不兼容。')
    require(struct.unpack_from('<I',raw,0x20)[0]==0x4000,'ARM9物理起点不兼容。')
    code=rom.loadArm9();movement=match_engine(rom,code,profile);files=resource_files(rom)
    for path,digest in profile['required_files'].items():
        require(path in files and matches(sha(files[path]),digest),
                '资料/字体底本不兼容：'+path+'。异版汉化或改数值需另适配。')
    for path,required in profile['required_pak_members'].items():
        members=resources.pak_members(files[path])
        for name,digest in required.items():
            require(name in members and matches(sha(members[name]),digest),'字体/资料成员不兼容：'+path+'/'+name)
    for path,required in profile['required_models'].items():
        members=resources.pak_members(files[path])
        require({n for n in members if n.endswith('.MOG')}==set(required),'模型目录不同：'+path)
        for name,digest in required.items():
            require(matches(sha(members[name]),digest),'模型已更改，需要重新适配图鉴：'+path+'/'+name)
    menu=resources.pak_members(files['Menu/pack_data.pak'])
    # 已存在图鉴 PIC 时，只有内容与本补丁资产完全一致才允许继续（幂等补装引擎）；
    # 内容不同说明是别人的同名资源，不能覆盖。
    existing=set(profile['new_menu_members'])&menu.keys()
    require(not existing or all(matches(sha(menu[n]),profile['assets'][n]['sha256']) for n in existing),
            '已有图鉴PIC资源（内容与本补丁不同），检测到重复/部分补丁。')
    root=resources.pak_members(files['pack_data.pak'])
    start,count=struct.unpack_from('<HH',root['SWINTBLB.STH'],280*4)
    require(count==9,'主菜单帮助窗口已安装或不兼容。')
    cmap=resources.nftr_map(files['LC12.NFTR'])
    require(all(cmap.get(cp,65535)==65535 for cp in [*range(0xf100,0xf108),0xf200]),'图鉴PUA字位已占用，检测到部分补丁。')
    rsa=struct.unpack_from('<I',raw,0x1000)[0]
    if rsa:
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
    # 图鉴 PIC 已存在且内容与本补丁完全一致时保留原样（半装 ROM 的幂等补装）；
    # 内容不同则拒绝 —— 那是别人的同名资源，不能覆盖。
    oldmenu=resources.pak_members(files['Menu/pack_data.pak'])
    existing={n for n in profile['new_menu_members'] if n in oldmenu}
    require(not existing or all(matches(sha(oldmenu[n]),sha(assets[n])) for n in existing),
            '已有图鉴PIC资源（内容与本补丁不同），无法安全覆盖。')
    menu=resources.rebuild_pak(files['Menu/pack_data.pak'],
                              additions={n:assets[n] for n in profile['new_menu_members'] if n not in existing})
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
    rsa=struct.unpack_from('<I',raw,0x1000)[0]
    has_rsa=rsa>=0x4000 and rsa+0x88<=len(raw)
    if has_rsa: out[rsa:rsa+0x88]=raw[rsa:rsa+0x88]
    free=[(0x4000,rsa),(rsa+0x88,len(raw))] if has_rsa else [(0x4000,len(raw))]
    oldfnt,nfnt=struct.unpack_from('<II',raw,0x40);fnt=raw[oldfnt:oldfnt+nfnt]
    oldfat,nfat=struct.unpack_from('<II',raw,0x48)
    require(nfat==len(rom.files)*8,'FAT length mismatch')
    cursor=0x4000;placements=[]
    # 扩展版（>64MiB）文件数上千，512 对齐会浪费大量空间，改 4 字节对齐
    align=4 if len(raw)>0x4000000 else 512
    def place(label,value,fixed=None):
        nonlocal cursor,free
        value=bytes(value);selected=None
        for index,(lo,hi) in enumerate(free):
            start=((lo+align-1)&~(align-1)) if fixed is None else fixed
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
    used=max(cursor,(rsa+0x88) if has_rsa else cursor);require(used<=len(raw),'Used ROM size overflow')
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
    require(len(result)==len(raw) and len(raw) in profile.get('allowed_ROM_capacities',[profile['ROM_capacity']]),
            'Output capacity mismatch')
    require(len(final.files)==len(original.files) and filenames(final)==filenames(original),'Original filenames/IDs changed')
    changed={original.filenames.filenameOf(i) for i in range(len(original.files)) if original.files[i]!=final.files[i]}
    # 实际变更必须是「打算替换」的子集；重建后与原文件字节相同的文件（如本来就已含
    # 图鉴PIC的菜单包）不算变更，但其最终内容仍由下面的逐文件比对校验。
    require(changed<=set(replacements),'Output has unlisted NitroFS changes')
    for fid,payload in enumerate(original.files):
        name=original.filenames.filenameOf(fid)
        require(final.files[fid]==replacements.get(name,payload),'Original target file was not retained')
    rsa=struct.unpack_from('<I',raw,0x1000)[0]
    has_rsa=rsa>=0x4000 and rsa+0x88<=len(raw)
    metadata_attrs=('arm7','arm9PostData','arm9OverlayTable','arm7OverlayTable','iconBanner',
                    'arm9RamAddress','arm9EntryAddress','arm7RamAddress','arm7EntryAddress',
                    'secureAreaChecksum')
    if has_rsa: metadata_attrs+=('rsaSignature',)
    for attr in metadata_attrs:
        require(getattr(final,attr)==getattr(original,attr),'Unlisted target metadata/payload changed: '+attr)
    oldfnt,nfnt=struct.unpack_from('<II',raw,0x40);newfnt=struct.unpack_from('<I',result,0x40)[0]
    require(raw[oldfnt:oldfnt+nfnt]==result[newfnt:newfnt+nfnt],'FNT payload changed')
    allowedheader=set()
    for at in (0x20,0x2c,0x30,0x40,0x48,0x50,0x58,0x68,0x80):
        allowedheader.update(range(at,at+4))
    allowedheader.update((0x15e,0x15f))
    require(all(i in allowedheader or a==b for i,(a,b) in enumerate(zip(raw[:0x4000],result[:0x4000]))),'Unlisted header/prefix change')
    if has_rsa:
        require(result[rsa:rsa+0x88]==raw[rsa:rsa+0x88] and result[0x1000:0x1004]==raw[0x1000:0x1004],
                'Original RSA block/pointer changed')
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
    return {'passed':True,'changed_files':sorted(changed),'unchanged_file_payloads':len(original.files)-len(replacements),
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
    parser.add_argument('--profile',type=Path,default=None,
                        help='使用指定的 profile 清单（一键兼容派生用）；默认用随包清单')
    args=parser.parse_args(argv)
    if hasattr(sys.stdout,'reconfigure'):
        sys.stdout.reconfigure(encoding='utf8')
    profile,assets,profileSHA=read_profile(args.profile);source=args.input.expanduser().resolve()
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
