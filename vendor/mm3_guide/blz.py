"""Lossless BLZ with one-byte lazy matching; no logical program changes.

The token/header format and raw-prefix cutoff follow ndspy/CUE's encoder.
This local encoder only selects legal LZ matches differently. Every result is
decoded independently and compared before being returned to the builder.
"""
import struct,hashlib
from ndspy import codeCompression

def lz(data):
    def search(pos):
        start=max(0,pos-0x1002);lo=0;hi=min(18,len(data)-pos);best=(0,0)
        while lo<=hi:
            length=(lo+hi)//2
            at=data.rfind(data[pos:pos+length],start,pos)
            if at<0:hi=length-1
            else:
                if length>best[1]:best=(at,length)
                lo=length+1
        return best
    result=bytearray();current=0;ignorableD=ignorableC=bestSavings=0
    while current<len(data):
        flag_at=len(result);result.append(0);ignorableC+=1;flags=0
        for bit in range(8):
            if current>=len(data):continue
            at,length=search(current)
            if 3<=length<18:
                following=search(current+1)[1]
                if following>length+1:length=0
            if length>2:
                distance=current-at-3
                assert 0<=distance<=0xfff
                flags|=1<<(7-bit)
                result.extend([((length-3)<<4)|(distance>>8),distance&255])
                current+=length;ignorableD+=length;ignorableC+=2
            else:
                result.append(data[current]);current+=1;ignorableD+=1;ignorableC+=1
            savings=current-len(result)
            if savings>bestSavings:ignorableD=ignorableC=0;bestSavings=savings
        result[flag_at]=flags
    return bytes(result),ignorableD,ignorableC

def encode_body(data):
    stream,raw_count,ignored=lz(bytes(reversed(data)))
    stream=bytearray(reversed(stream))
    if not stream or len(data)+4<((len(stream)+3)&~4)+8:
        out=bytearray(data);out.extend(bytes(-len(out)%4));out.extend(bytes(4));return bytes(out)
    comp_len=len(stream)-ignored;head_len=8
    out=bytearray(data[:raw_count])+stream[ignored:]
    extra=len(data)-len(out)
    while len(out)%4:out.append(255);head_len+=1
    at=len(out);out.extend(bytes(8))
    struct.pack_into('<I',out,at,comp_len+head_len);out[at+3]=head_len
    struct.pack_into('<I',out,at+4,extra-head_len)
    return bytes(out)

def encode_arm9(code):
    logical=bytearray(code.save(compress=False));cs=code.codeSettingsOffs
    assert cs is not None and cs+24<0x4000
    greedy=code.save(compress=True)
    encoded=bytearray(logical[:0x4000])+encode_body(logical[0x4000:])
    struct.pack_into('<I',encoded,cs+20,code.ramAddress+len(encoded))
    expected=bytearray(logical)
    struct.pack_into('<I',expected,cs+20,code.ramAddress+len(encoded))
    decoded=codeCompression.decompress(encoded)
    assert decoded==expected
    # Greedy and lazy encodings represent the same logical code/settings,
    # with only the required physical compressed-end address differing.
    old=bytearray(codeCompression.decompress(greedy));struct.pack_into('<I',old,cs+20,0)
    normalized=bytearray(decoded);struct.pack_into('<I',normalized,cs+20,0)
    assert old==normalized
    proof=dict(passed=True,method='BLZ legal-token lazy matching, no logical code changes',
        greedy_bytes=len(greedy),encoded_bytes=len(encoded),saved_bytes=len(greedy)-len(encoded),
        decompressed_equal_to_greedy_except_required_SDK_physical_end=True,
        normalized_decompressed_sha256=hashlib.sha256(normalized).hexdigest(),
        compressedStaticEnd=hex(code.ramAddress+len(encoded)),
        native_SDK_decompression_required_by_parent=True)
    return bytes(encoded),proof
