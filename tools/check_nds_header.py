# -*- coding: utf-8 -*-
"""NDS ROM 头部完整性检查 —— 排掉「ROM 本身有问题」这条线

很多模拟器 / 烧录卡会检查头部 CRC：
  · 0x15C  logo CRC16（对 0x0C0..0x0FF 的 Nintendo logo 算）
  · 0x15E  header CRC16（对 0x000..0x15B 算，跳过 0x15C/0x15D）

头部不对时的表现因环境而异：
  · 某些模拟器忽略 → 看着正常
  · 某些模拟器 / 烧录卡走降级路径 → 时序、VRAM 初始化不同 → 画面异常

这正是「同一份 ROM 换台机器就不一样」的典型来源之一。

用法：
    python check_nds_header.py <ROM.nds> [<ROM2.nds> ...]
"""
import sys

LOGO = bytes.fromhex(
    "24ffae51699aa2213d84820a84e409ad11248b98c0817f21a352be199309ce20"
    "10464a4af82731ec58c7e83382e3cebf85f4df94ce4b09c194568ac01372a7fc"
    "9f844d73a3ca9a615897a327fc039876231dc7610304ae56bf38840040a70efd"
    "ff52fe036f9530f197fbc08560d68025a963be03014e38e2f9a234ffbb3e0344"
    "780090cb88113a9465c07c6387f03cafd625e48b380aac7221d4f807")


def crc16(data, start=0xFFFF):
    c = start
    for b in data:
        c ^= b
        for _ in range(8):
            if c & 1:
                c = (c >> 1) ^ 0xA001
            else:
                c >>= 1
    return c & 0xFFFF


def check(path):
    d = open(path, 'rb').read()
    print("%s" % path)
    print("  大小 %d 字节" % len(d))

    title = d[0x000:0x00C]
    code = d[0x00C:0x010]
    maker = d[0x010:0x012]
    print("  标题  %s" % title.split(b'\x00')[0].decode('ascii', 'replace'))
    print("  代码  %s   厂商 %s" % (code.decode('ascii', 'replace'),
                                    maker.decode('ascii', 'replace')))

    # logo CRC
    logo = d[0x0C0:0x100]
    logo_ok_bytes = logo == LOGO
    logo_crc_stored = int.from_bytes(d[0x15C:0x15E], 'little')
    logo_crc_calc = crc16(logo)
    # 官方规则：算 logo 时把已存的 CRC 当成初值求补
    logo_crc_calc2 = (crc16(logo, logo_crc_stored) ^ 0xFFFF) & 0xFFFF

    # header CRC
    hdr_crc_stored = int.from_bytes(d[0x15E:0x160], 'little')
    hdr_crc_calc = crc16(d[0x000:0x15E])

    print("  Nintendo logo 字节 %s" % ("一致" if logo_ok_bytes else "★ 不一致"))
    print("  logo CRC16    存储 0x%04X  计算 0x%04X  %s"
          % (logo_crc_stored, logo_crc_calc,
             "OK" if logo_crc_stored == logo_crc_calc else "★ 不符"))
    print("  header CRC16  存储 0x%04X  计算 0x%04X  %s"
          % (hdr_crc_stored, hdr_crc_calc,
             "OK" if hdr_crc_stored == hdr_crc_calc else "★ 不符"))
    print("  ARM9  ROM偏移 0x%08X  入口 0x%08X  RAM 0x%08X  大小 0x%X"
          % (int.from_bytes(d[0x20:0x24], 'little'),
             int.from_bytes(d[0x24:0x28], 'little'),
             int.from_bytes(d[0x28:0x2C], 'little'),
             int.from_bytes(d[0x2C:0x30], 'little')))
    print("  ARM7  ROM偏移 0x%08X  入口 0x%08X  RAM 0x%08X  大小 0x%X"
          % (int.from_bytes(d[0x30:0x34], 'little'),
             int.from_bytes(d[0x34:0x38], 'little'),
             int.from_bytes(d[0x38:0x3C], 'little'),
             int.from_bytes(d[0x3C:0x40], 'little')))
    print()


def main(argv):
    files = argv[1:]
    if not files:
        print(__doc__)
        return 1
    for f in files:
        try:
            check(f)
        except Exception as e:
            print("%s 检查失败: %s\n" % (f, e))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
