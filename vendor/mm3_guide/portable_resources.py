"""Target-owned MM3 resource transformations, stdlib only, no filesystem I/O.

Native text is returned as u16 code units. Never decode a translated ROM's
code units as Unicode. The caller supplies decompression for SET resources.
All validation uses explicit exceptions and therefore works under python -O.
"""
import hashlib
import struct


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def matches(value, expected):
    """兼容多底本：expected 可为单个哈希，或允许哈希列表。"""
    allowed = expected if isinstance(expected, list) else [expected]
    return value in allowed


def u16(data, at):
    return struct.unpack_from('<H', data, at)[0]


def native_string(blob, at):
    require(0 <= at < len(blob) and at % 2 == 0, 'Invalid native string offset')
    out=[]
    for pos in range(at, len(blob)-1, 2):
        cp=u16(blob,pos)
        if cp == 0:
            return out
        out.append(cp)
    raise ValueError('Unterminated native string')


def pak_index(blob):
    require(len(blob)>=8,'Truncated PAK')
    count,fat,pool,pos=struct.unpack_from('<4H',blob)
    require(fat+8*count<=len(blob),'PAK FAT out of bounds')
    pending={0:''};result={};seen=set()
    while pending:
        node=min(pending);prefix=pending.pop(node)
        require(pos not in seen and pos+2<=len(blob),'PAK tree cycle or truncation')
        seen.add(pos)
        segments=u16(blob,pos);pos+=2
        for _ in range(segments):
            require(pos+4<=len(blob),'Truncated PAK edge')
            so,fid=struct.unpack_from('<HH',blob,pos);pos+=4
            start=pool+so
            require(start<len(blob),'PAK name out of bounds')
            try:
                end=blob.index(0,start)
                name=prefix+blob[start:end].decode('ascii')
            except (ValueError,UnicodeDecodeError) as error:
                raise ValueError('Invalid PAK name') from error
            if fid&1:
                record=fat+(fid-1)*4
                require(fat<=record and record+8<=fat+count*8,'PAK member ID out of bounds')
                size,offset=struct.unpack_from('<II',blob,record)
                require(offset+size<=len(blob) and name not in result,'Invalid or duplicate PAK payload')
                result[name]=(record,offset,offset+size)
            else:
                require(fid//2<len(blob),'PAK child out of bounds')
                pending[fid]=name
    require(len(result)==count,'PAK member count mismatch')
    require({(record-fat)//8 for record,_,_ in result.values()}==set(range(count)),'PAK local IDs not unique')
    return result


def pak_members(blob):
    return {name:blob[a:z] for name,(_,a,z) in pak_index(blob).items()}


def rebuild_pak(blob, replacements=None, additions=None):
    """Preserve existing leaf IDs/payloads and append new names after old IDs."""
    replacements=dict(replacements or {});additions=dict(additions or {})
    old=pak_index(blob)
    require(replacements.keys()<=old.keys(),'Replacement names missing from target PAK')
    require(not old.keys()&additions.keys(),'A new PAK name already exists (possible previous patch)')
    oldfat=u16(blob,2)
    ordered=sorted(old,key=lambda n:old[n][0]);names=ordered+sorted(additions)
    payloads=pak_members(blob);payloads.update(replacements);payloads.update(additions)
    root={}
    for index,name in enumerate(names):
        require(name and all(ord(c)<128 for c in name),'Invalid PAK name')
        node=root
        for letter in name:
            node=node.setdefault(letter,{})
        require(None not in node,'Duplicate PAK name')
        node[None]=index
    nodes=[root];node_ids={id(root):0};edges=[];cursor=0
    while cursor<len(nodes):
        row=[]
        for letter,child in sorted((k,v) for k,v in nodes[cursor].items() if k is not None):
            segment=letter
            while None not in child and len(child)==1:
                letter,child=next(iter(child.items()));segment+=letter
            if None in child:
                require(len(child)==1,'PAK filename is a prefix of another filename')
                target=child[None]*2+1
            else:
                node_ids[id(child)]=len(nodes)*2;nodes.append(child);target=node_ids[id(child)]
            row.append((segment,target))
        edges.append(row);cursor+=1
    strings=bytearray();offsets={}
    for row in edges:
        for segment,_ in row:
            if segment not in offsets:
                offsets[segment]=8+len(strings);strings.extend(segment.encode('ascii')+b'\0')
    root_offset=(8+len(strings)+1)&~1
    node_offsets=[];position=root_offset
    for row in edges:
        node_offsets.append(position);position+=2+4*len(row)
    fat=(position+3)&~3
    require(max(fat,root_offset,max(offsets.values(),default=0))<32768,'PAK name tree exceeds u16 encoding')
    require(len(names)<32768,'Too many PAK members')
    out=bytearray(struct.pack('<4H',len(names),fat,0,root_offset));out.extend(strings)
    out.extend(bytes(root_offset-len(out)))
    for row in edges:
        out.extend(struct.pack('<H',len(row)))
        for segment,target in row:
            if not target&1:
                target=node_offsets[target//2]*2
            out.extend(struct.pack('<HH',offsets[segment],target))
    out.extend(bytes(fat-len(out)));out.extend(bytes(8*len(names)))
    aliases={}
    for index,name in enumerate(names):
        payload=bytes(payloads[name]);key=(len(payload),sha(payload))
        if key not in aliases:
            out.extend(bytes(-len(out)%4));aliases[key]=len(out);out.extend(payload)
        struct.pack_into('<II',out,fat+index*8,len(payload),aliases[key])
    final=bytes(out);index=pak_index(final)
    require(pak_members(final)==payloads,'PAK payload verification failed')
    require(all((index[n][0]-fat)//8==(old[n][0]-oldfat)//8 for n in old),'Original PAK local IDs changed')
    return final


def patch_main_menu_window(root_pak):
    """Copy target window280, grow its frame and append Help, retain old blocks."""
    members=pak_members(root_pak);headers=members['SWINTBLB.STH'];windows=members['SWINTBLB.STW']
    require(len(headers)>=281*4 and len(windows)%48==0,'Unsupported window tables')
    start,count=struct.unpack_from('<HH',headers,280*4)
    require(count==9 and (start+count)*48<=len(windows),'Window280 is already patched or unsupported')
    block=bytearray(windows[start*48:(start+count)*48])
    frame=struct.unpack_from('<12i',block)
    row=struct.unpack_from('<12i',block,7*48)
    require(frame[:3]==(0,2,1) and frame[9]==92,'Unsupported main frame descriptor')
    require(row[:4]==(0,4,0,11) and row[7]==125,'Unsupported main row descriptor')
    struct.pack_into('<i',block,9*4,108)
    newrow=bytearray(block[7*48:8*48]);struct.pack_into('<i',newrow,3*4,69);struct.pack_into('<i',newrow,7*4,140)
    block[8*48:8*48]=newrow
    newstart=len(windows)//48
    require(newstart<=65535,'Window offset overflow')
    edited=bytearray(headers);struct.pack_into('<HH',edited,280*4,newstart,10)
    final=rebuild_pak(root_pak,{'SWINTBLB.STH':bytes(edited),'SWINTBLB.STW':windows+block})
    after=pak_members(final)
    require(after['SWINTBLB.STW'][:len(windows)]==windows,'Original window definitions changed')
    require(all(headers[i:i+4]==edited[i:i+4] for i in range(0,len(headers),4) if i!=280*4),'Unrelated window headers changed')
    return final,{'window_id':280,'old_start':start,'new_start':newstart,'old_count':9,'new_count':10}


def nftr_map(font):
    require(font[:4]==b'RTFN' and len(font)>=0x2c,'Unsupported NFTR')
    out={};off=struct.unpack_from('<I',font,0x28)[0];seen=set()
    while off:
        require(off not in seen and 8<=off and off+12<=len(font) and font[off-8:off-4]==b'PAMC','Invalid NFTR CMAP chain')
        seen.add(off);low,high,kind=struct.unpack_from('<HHH',font,off)
        require(low<=high and kind in (0,1,2),'Invalid NFTR CMAP kind/range')
        sparse={}
        if kind==2:
            n=u16(font,off+12)
            require(off+14+4*n<=len(font),'Truncated sparse CMAP')
            sparse=dict(struct.unpack_from('<HH',font,off+14+4*i) for i in range(n))
        for cp in range(low,high+1):
            if cp in out:
                continue
            if kind==0:
                gi=u16(font,off+12)+cp-low
            elif kind==1:
                gi=u16(font,off+12+(cp-low)*2)
            else:
                gi=sparse.get(cp,65535)
            out[cp]=gi
        off=struct.unpack_from('<I',font,off+8)[0]
    return out


def nftr_metrics(font,gi):
    off=struct.unpack_from('<I',font,0x24)[0];seen=set()
    while off:
        require(off not in seen and off+8<=len(font),'Invalid NFTR CWDH chain')
        seen.add(off);low,high,nextoff=struct.unpack_from('<HHI',font,off)
        if low<=gi<=high:
            require(off+11+(gi-low)*3<=len(font),'Truncated NFTR metrics')
            return font[off+8+(gi-low)*3:off+11+(gi-low)*3]
        off=nextoff
    raise ValueError('NFTR glyph has no width record')


def nftr_info(font):
    off=struct.unpack_from('<I',font,0x20)[0]
    require(8<=off and font[off-8:off-4]==b'PLGC' and off+8<=len(font),'Invalid NFTR CGLP')
    width,height=font[off:off+2];stride=u16(font,off+2);depth=font[off+6]
    size=struct.unpack_from('<I',font,off-4)[0]
    require(stride>0 and size>=16 and off-8+size<=len(font),'Invalid NFTR glyph allocation')
    return {'base':off+8,'width':width,'height':height,'stride':stride,'depth':depth,'count':(size-16)//stride}


def nftr_glyph(font,cp):
    gi=nftr_map(font).get(cp,65535);info=nftr_info(font)
    require(gi!=65535 and gi<info['count'],'Required NFTR glyph is missing')
    at=info['base']+gi*info['stride']
    return font[at:at+info['stride']],nftr_metrics(font,gi)


def append_nftr_glyphs(font,additions):
    """Add {PUA_code: (full_cell_bytes, 3_metric_bytes)}, preserving old font."""
    if not additions:
        return bytes(font)
    cmap=nftr_map(font);info=nftr_info(font);stride=info['stride'];count=info['count']
    require(all(0xe000<=cp<=0xf8ff and cmap.get(cp,65535)==65535 for cp in additions),'PUA collision in target font')
    require(count+len(additions)<=65535,'Too many NFTR glyphs')
    chunks=[];at=u16(font,12)
    for _ in range(u16(font,14)):
        require(at+8<=len(font),'Truncated NFTR block')
        size=struct.unpack_from('<I',font,at+4)[0]
        require(size>=8 and at+size<=len(font),'Invalid NFTR block length')
        chunks.append(bytearray(font[at:at+size]));at+=size
    require(at==len(font),'Trailing NFTR bytes are unsupported')
    index=next(i for i,c in enumerate(chunks) if c[:4]==b'PLGC');old=chunks[index]
    ordered=sorted(additions);extended=bytearray(old[:16+count*stride])
    for cp in ordered:
        cell,metrics=additions[cp]
        require(len(cell)==stride and len(metrics)==3,'Donor NFTR cell or metric size mismatch')
        extended.extend(cell)
    extended.extend(bytes(-len(extended)%4));struct.pack_into('<I',extended,4,len(extended));chunks[index]=extended
    cwdh=bytearray(b'HDWC'+bytes(4)+struct.pack('<HHI',count,count+len(ordered)-1,0))
    cwdh.extend(b''.join(additions[cp][1] for cp in ordered));cwdh.extend(bytes(-len(cwdh)%4))
    struct.pack_into('<I',cwdh,4,len(cwdh));chunks.append(cwdh)
    firstmap=next(i for i,c in enumerate(chunks) if c[:4]==b'PAMC')
    for i,cp in reversed(list(enumerate(ordered))):
        chunks.insert(firstmap,bytearray(b'PAMC'+struct.pack('<IHHHHIHH',24,cp,cp,0,0,0,count+i,0)))
    positions=[];cursor=u16(font,12)
    for chunk in chunks:
        positions.append(cursor);cursor+=len(chunk)
    for i,chunk in enumerate(chunks):
        tag=chunk[:4]
        if tag==b'FNIF':
            for field,kind in [(16,b'PLGC'),(20,b'HDWC'),(24,b'PAMC')]:
                j=next(j for j,c in enumerate(chunks) if c[:4]==kind)
                struct.pack_into('<I',chunk,field,positions[j]+8)
        elif tag in (b'HDWC',b'PAMC'):
            j=next((j for j in range(i+1,len(chunks)) if chunks[j][:4]==tag),None)
            struct.pack_into('<I',chunk,12 if tag==b'HDWC' else 16,positions[j]+8 if j is not None else 0)
    header=bytearray(font[:u16(font,12)]);struct.pack_into('<I',header,8,cursor);struct.pack_into('<H',header,14,len(chunks))
    final=bytes(header)+b''.join(chunks);newmap=nftr_map(final);newinfo=nftr_info(final)
    require(all(newmap.get(cp,65535)==gi for cp,gi in cmap.items() if cp not in additions),'Original NFTR code mapping changed')
    oldcells=font[info['base']:info['base']+count*stride]
    require(final[newinfo['base']:newinfo['base']+count*stride]==oldcells,'Original NFTR glyph pixels changed')
    require(all(nftr_metrics(final,gi)==nftr_metrics(font,gi) for gi in range(count)),'Original NFTR metrics changed')
    require(all(nftr_glyph(final,cp)==additions[cp] for cp in additions),'Added NFTR glyph verification failed')
    return final


def append_ui_glyphs(target_font,donor_font,donor_codes):
    """Map fixed UI donor codes to unused PUA codes; retain all target glyphs.

    The returned map MUST be used when serializing every new UI string; names
    and native descriptions keep target codes. No whole-font replacement.
    """
    ti,di=nftr_info(target_font),nftr_info(donor_font)
    require(all(ti[k]==di[k] for k in ('width','height','stride','depth')),'UI donor NFTR cell format mismatch')
    occupied=nftr_map(target_font);nextcp=0xe000;mapping={};additions={}
    for cp in sorted(set(donor_codes)):
        while nextcp<=0xf8ff and occupied.get(nextcp,65535)!=65535:
            nextcp+=1
        require(nextcp<=0xf8ff,'No free PUA code for UI labels')
        mapping[cp]=nextcp;additions[nextcp]=nftr_glyph(donor_font,cp);nextcp+=1
    return append_nftr_glyphs(target_font,additions),mapping


def set_strings(blob):
    require(blob[:4]==b'SETU' and len(blob)>=8,'Invalid decompressed SET resource')
    count=struct.unpack_from('<I',blob,4)[0]
    require(8+4*count<=len(blob),'Truncated SET table')
    result=[]
    for i in range(count):
        at=struct.unpack_from('<I',blob,8+4*i)[0]
        require(at==0 or 8+4*count<=at<len(blob),'Invalid SET string offset')
        result.append(native_string(blob,at) if at else [])
    return result


def extract_native_sources(files,main,unpack):
    """Extract target names/data by native IDs for CN and JP catalog builders.

    files is {NitroFS_path: bytes}; main is decompressed ARM9 main section.
    unpack is the installer's pure byte decompressor (LZ10/11/raw wrapper).
    """
    data=pak_members(files['xls/data/pack_data.pak']);texts=pak_members(files['xls/pack_data.pak'])
    monster=data['ENE_MONSTER.ARR'];item=data['ITEMLIST.ARR']
    require(len(monster)==515*108 and len(item)==1607*12,'Unsupported MM3 table layout')
    desc=set_strings(unpack(texts['SETUMEI_ITEM.SET']));skilldesc=set_strings(unpack(texts['SETUMEI_TOKUGI.SET']))
    require(len(desc)==1607 and len(skilldesc)==77,'Unsupported MM3 description table counts')
    monsters=[]
    for i in range(515):
        row=monster[i*108:(i+1)*108]
        monsters.append({'id':i,'name_codes':native_string(data['ENE_MONSTER.NAM'],u16(row,0)),
            'model_id':u16(row,2),'model_variant':row[0x12],'level':row[0x15],
            'hp':u16(row,4),'attack':u16(row,6),'defense':u16(row,8),'speed':u16(row,10),
            'experience':u16(row,12),'money':u16(row,14),
            'drops':[{'item_id':u16(row,off),'weight':u16(row,off+2)} for off in (0x60,0x64,0x68)]})
    items=[]
    for i in range(1607):
        row=item[i*12:(i+1)*12]
        items.append({'id':i,'name_codes':native_string(data['ITEMLIST.NAM'],u16(row,0)),
            'category':row[2],'detail_index':u16(row,10),'description_codes':desc[i],'raw':row.hex()})
    require(all(0<=drop['item_id']<1607 for row in monsters for drop in row['drops']),'Invalid target drop ID')
    skills=[]
    require(len(main)>=0xe6d48+77*14,'ARM9 skill descriptors missing')
    for i in range(77):
        row=main[0xe6d48+i*14:0xe6d48+(i+1)*14]
        skills.append({'id':i,'name_codes':native_string(data['SKILL_TABLE.NAM'],u16(row,0)),
                       'description_codes':skilldesc[i],'raw':row.hex()})
    maparr=data['MAP_INFO.ARR'];require(len(maparr)==363*20,'Unsupported map table layout')
    maps=[]
    for i in range(363):
        row=maparr[i*20:(i+1)*20]
        maps.append({'id':i,'name_codes':native_string(data['MAP_INFOW.NAM'],u16(row,2)),'raw':row.hex()})
    return {'monsters':monsters,'items':items,'skills':skills,'maps':maps,
            'source_members_sha256':{n:sha(v) for n,v in data.items()},
            'native_u16_preserved':True}
