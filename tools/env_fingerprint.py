# -*- coding: utf-8 -*-
"""环境指纹：把「我这边」和「玩家那边」可能不同的东西逐项列出来。

重点四类：
  1. NDS 头部 logo / CRC —— 真 BIOS 启动会校验 logo，失败会走降级路径
  2. 存档大小 / 是否空档
  3. BIOS / firmware 文件是否存在（决定用真 BIOS 还是 HLE 模拟）
  4. 金手指是否写到图鉴驻留段所在的 RAM 区间

用法：
    python env_fingerprint.py <ROM.nds> [<存档.sav>] [<金手指.mch>] ...
"""
import hashlib
import os
import sys

OFFICIAL_LOGO = bytes.fromhex(
    "24ffae51699aa2213d84820a84e409ad"
    "11248b98c0817f21a352be199309ce20"
    "10464a4af82731ec58c7e83382e3cebf"
    "85f4df94ce4b09c194568ac01372a7fc"
    "9f844d73a3ca9a615897a327fc039876"
    "231dc7610304ae56bf38840040a70efd"
    "ff52fe036f9530f197fbc08560d68025"
    "a963be03014e38e2f9a234ffbb3e0344"
    "780090cb88113a9465c07c6387f03caf"
    "d4" + "c0")

SAVE_SIZES = {
    512: "EEPROM 512B", 8192: "EEPROM 8KB", 65536: "EEPROM 64KB",
    262144: "FLASH 256KB", 524288: "FLASH 512KB", 1048576: "FLASH 1MB",
}


def crc16(data, start=0xFFFF):
    c = start
    for b in data:
        c ^= b
        for _ in range(8):
            c = (c >> 1) ^ 0xA001 if c & 1 else c >> 1
    return c & 0xFFFF


def check_rom(path):
    d = open(path, 'rb').read()
    print("ROM   %s" % os.path.basename(path))
    print("      %d 字节  SHA256 %s" % (len(d), hashlib.sha256(d).hexdigest().upper()[:32]))

    logo = d[0xC0:0x15C]     # 官方 logo 是 156 字节，0x0C0..0x15C
    same = logo == OFFICIAL_LOGO
    print("      Nintendo logo : %s" % ("与官方一致" if same else "★ 与官方不同（汉化补丁改过）"))
    if not same:
        n = min(len(logo), len(OFFICIAL_LOGO))
        diff = [i for i in range(n) if logo[i] != OFFICIAL_LOGO[i]]
        print("        差异 %d 字节  偏移 %s" % (len(diff), [hex(0xC0 + i) for i in diff[:10]]))

    hdr = int.from_bytes(d[0x15E:0x160], 'little')
    calc = crc16(d[0x000:0x15E])
    print("      header CRC16  : 存储 %04X  计算 %04X  %s"
          % (hdr, calc, "OK" if hdr == calc else "★ 不符"))

    print("      标题/代码     : %s / %s"
          % (d[0x000:0x00C].split(b'\x00')[0].decode('ascii', 'replace'),
             d[0x00C:0x010].decode('ascii', 'replace')))
    print()


def check_sav(path):
    if not os.path.exists(path):
        print("SAV   %s  不存在" % os.path.basename(path))
        return
    n = os.path.getsize(path)
    d = open(path, 'rb').read()
    blank = all(b == 0 for b in d[:4096]) or all(b == 0xFF for b in d[:4096])
    print("SAV   %s  %d 字节（%s）%s"
          % (os.path.basename(path), n, SAVE_SIZES.get(n, "★ 非标准大小"),
             "  ← 空存档" if blank else ""))
    print("      头部 16 字节  %s" % d[:16].hex())
    print()


def check_bios(dirs):
    names = ('biosnds7.rom', 'biosnds9.rom', 'firmware.bin')
    print("BIOS  扫描：")
    any_found = False
    for d in dirs:
        if not os.path.isdir(d):
            continue
        found = []
        for n in names:
            p = os.path.join(d, n)
            if os.path.exists(p):
                found.append((n, os.path.getsize(p),
                              hashlib.sha256(open(p, 'rb').read()).hexdigest().upper()[:16]))
        if found:
            any_found = True
            print("      %s" % d)
            for n, sz, h in found:
                print("         %-16s %8d  %s" % (n, sz, h))
    if not any_found:
        print("      没有 BIOS / firmware 文件 → 全部走 HLE 模拟")
    print()


def check_cheats(path, lo, hi):
    if not os.path.exists(path):
        print("金手指 %s  不存在" % os.path.basename(path))
        return
    txt = open(path, 'rb').read().decode('utf-8', 'replace')
    print("金手指 %s  %d 字节" % (os.path.basename(path), len(txt)))
    addrs = []
    for line in txt.splitlines():
        parts = line.strip().split()
        if len(parts) >= 2 and len(parts[0]) == 8:
            try:
                a = int(parts[0], 16)
            except ValueError:
                continue
            if 0x02000000 <= a <= 0x02400000:
                addrs.append(a)
    if not addrs:
        print("      没有涉及 RAM 的地址")
        print()
        return
    print("      RAM 地址 %d 条，范围 0x%08X..0x%08X"
          % (len(addrs), min(addrs), max(addrs)))
    clash = [a for a in addrs if lo <= a < hi]
    print("      与图鉴驻留段 0x%08X..0x%08X 冲突：%s"
          % (lo, hi, [hex(a) for a in clash] if clash else "无"))
    print()


def main(argv):
    args = argv[1:]
    if not args:
        print(__doc__)
        return 1
    print("=" * 72)
    print("环境指纹")
    print("=" * 72)
    for a in args:
        if a.lower().endswith('.nds'):
            check_rom(a)
    for a in args:
        if a.lower().endswith('.sav'):
            check_sav(a)
    check_bios([r"C:\Games\MM3", r"C:\Games\MM3\work",
                r"C:\Users\WETALWAX\Downloads\testnds",
                r"C:\Users\WETALWAX\Downloads\testnds\nds bios"])
    for a in args:
        if a.lower().endswith('.mch'):
            check_cheats(a, 0x02118454, 0x02143534)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
