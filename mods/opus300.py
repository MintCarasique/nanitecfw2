#!/usr/bin/env python3
"""opus300: Opus (.opus) playback for ECHO NANO V3.0.0.

  python3 mods/opus300.py IN.IMG OUT.IMG
  python3 mods/opus300.py --print-bytes          (regenerate PREBUILT, needs keystone)

IN.IMG: the official V3.0.0 NANOV300.IMG or the output of nanitec300 / turbo300.

The V2.0.0 opus mod (mods/opus.py, see mods/README.md) moved to V3.0.0:

- Codec core: V3.0.0's Ogg Vorbis codec image (segment 77) is byte-identical
  to V2.0.0's, code and data, so the same decoder (mods/opus/build/opus.bin,
  linked for that image) is appended and the Ogg codec slot pointed at it.
- Main core: the same hooks, at V3.0.0's addresses. The functions they hook
  (ReadDirEntry, MakeShortName, the Ogg tag reader, the Vorbis comment parser)
  are instruction-for-instruction the same as in V2.0.0, only moved, so the
  hook code is the V2.0.0 source with the new addresses.
- Settings > System settings > Music support: "OPUS:16bit/48kHz".
- Vorbis comment parser: a zero-length comment ends the list (tag padding).

Caves: the free tail of the old LRC dump after navilib (0x03051694..0x0305173C)
and the end of the dead FAT routine after nanitec300 (0x0305F0A4..0x0305F10C).
"""
import os, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
sys.path.insert(0, HERE)
from rkfw import parse_header, parse_stage                      # noqa: E402
import fwtool                                                   # noqa: E402
from nanitec300 import H, keystone_asm, apply_sites, thumb_bl   # noqa: E402
import opus                                                     # noqa: E402  (V2.0.0 mod: sources, decoder)

SEG, STOCK_CODE_SZ, TABLE_SLOT4 = opus.SEG, opus.STOCK_CODE_SZ, opus.TABLE_SLOT4

# V2.0.0 -> V3.0.0 (tools/reloc.py, 29/29 matches each)
MAP = {
    0x03077d00: 0x03077e74,   # volume type (3 = exFAT)
    0x0306a4fe: 0x0306adc6,   # unlock, called by ReadDirEntry
    0x0306f2d0: 0x0306e524,   # Ogg tag reader: compare with "vorbis"
    0x0306f2dc: 0x0306e530,   # Ogg tag reader: skip the rest of the page
    0x0305c952: 0x0305c99a,   # file seek
    0x0306efae: 0x0306e202,   # Vorbis comment parser
    0x0306f358: 0x0306e5ac,   # Ogg tag reader: after the comments
}
FDT_SITE = 0x0305B2F6        # ReadDirEntry: bl unlock          V2.0.0 0x0305B2AE
SN_SITE = 0x0305FC46         # MakeShortName epilogue           V2.0.0 0x0305FBFE
TAG_SITE = 0x0306E520        # Ogg tag reader: cmp r0, #3; bne  V2.0.0 0x0306F2CC
PAD_AT = 0x0306E25C          # Vorbis comment length check      V2.0.0 0x0306F008
SUP_BL = 0x0305356E          # Music support: entry 4 flag      V2.0.0 0x030534E6
SUP_CNT = 0x0305357E         # Music support: count 5           V2.0.0 0x030534F6

FS_AT = 0x03051694           # after navilib in the LRC dump cave (..0x0305173C)
SUP_AT = 0x030516E0
CAVE_END = 0x0305173C
TAG_AT = 0x0305F0A4          # after nanitec300's screen-off guard in the dead FAT routine (..0x0305F10C)
TAG_END = 0x0305F10C


USED = set()


def v3(src):
    for a, b in MAP.items():
        n = src.count(f'{a:#x}') + src.count(f'{a:#010x}')
        assert n <= 1, (hex(a), n)
        if n:
            USED.add(a)
        src = src.replace(f'{a:#010x}', f'{b:#010x}').replace(f'{a:#x}', f'{b:#x}')
    return src.replace(';', '//')


ASM_FS = v3(opus.ASM_FS)
ASM_TAG = v3(opus.ASM_TAG)
assert USED == set(MAP), 'every V2.0.0 address must be mapped'

# regenerated with --print-bytes
PREBUILT = {k: bytes.fromhex(v) for k, v in {
    'fs': '10b511480078032805d0e07a0f2802d0204600f00bf8bde8104019f08abb204600f004f803b00020bde8f083017a4f2908d1417a502905d1817a552902d1472141728172704700bf747e0703',
    'tag': '032801d10ff03cba4f2822d14498124988421ed1bdf8140146f26171884218d13a4601210120fdf766fc9df8042100206ff00701904204da2b5c01301944ff2bf8d00b463246414638460ff088f80ff05bba0ff01bba00bf70757354',
}.items()}


def block(name, src, at):
    b = keystone_asm(src, at)
    if b is None:
        return PREBUILT[name]
    if name in PREBUILT and PREBUILT[name] != b:
        raise SystemExit(f'opus300 {name}: keystone output differs from PREBUILT (run --print-bytes)')
    return b


def _bw(src, dst):
    b = bytearray(thumb_bl(src, dst))
    b[3] &= 0xbf                               # bl -> b.w
    return bytes(b)


def main_sites():
    fs = block('fs', ASM_FS, FS_AT)
    tag = block('tag', ASM_TAG, TAG_AT)
    assert FS_AT + len(fs) <= SUP_AT and TAG_AT + len(tag) <= TAG_END
    assert fs[0x1E:0x20] == H('2046')                         # sn_hook starts with mov r0, r4
    code = H('a0f84c10 02a2 0265 a0f85c10 7047 00bf')          # see opus.support_sites()
    sup = code + opus.SUP_STR.encode('utf-16le') + b'\0\0'
    assert SUP_AT + len(sup) <= CAVE_END
    return [
        (0, FS_AT, H('58253032585d0000'), None),              # the dump's strings, still stock
        (0, TAG_AT, H('012402d0002c08bf'), None),             # the FAT routine, still stock
        (0, FS_AT, None, fs),
        (0, TAG_AT, None, tag),
        (0, SUP_AT, None, sup),
        (0, FDT_SITE, H('0ff066fd'), thumb_bl(FDT_SITE, FS_AT)),       # bl unlock -> bl fdt_hook
        (0, SN_SITE, H('03b00020'), _bw(SN_SITE, FS_AT + 0x1E)),        # epilogue -> b.w sn_hook
        (0, TAG_SITE, H('032805d1'), _bw(TAG_SITE, TAG_AT)),            # -> b.w tag hook
        (0, PAD_AT, opus.PAD_SITE[2], opus.PAD_SITE[3]),               # zero-length comment ends the list
        (0, SUP_BL, H('a0f84c10'), thumb_bl(SUP_BL, SUP_AT)),
        (0, SUP_CNT, H('0522'), H('0622')),
    ]


def apply(raw):
    raw = bytearray(raw[:parse_header(bytes(raw))['size']])
    blob = open(opus.BLOB, 'rb').read()
    hdr = parse_header(bytes(raw))
    so, ss = hdr['stage'][3]
    _, segs = parse_stage(bytes(raw[so:so + ss]))
    if segs[SEG]['code_sz'] != STOCK_CODE_SZ:
        raise SystemExit(f"segment {SEG} code is {segs[SEG]['code_sz']:#x} bytes, expected {STOCK_CODE_SZ:#x} "
                         "(already patched?)")
    entry = opus.entry_addr()
    apply_sites(raw, [(SEG, TABLE_SLOT4, H('d1290000'), struct.pack('<I', entry | 1))] + main_sites())
    return fwtool.finalize(bytes(opus.grow_segment_code(raw, SEG, blob)))


if __name__ == '__main__':
    if sys.argv[1:] == ['--print-bytes']:
        print(f"    'fs': '{keystone_asm(ASM_FS, FS_AT).hex()}',")
        print(f"    'tag': '{keystone_asm(ASM_TAG, TAG_AT).hex()}',")
        raise SystemExit
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    out = apply(open(sys.argv[1], 'rb').read())
    open(sys.argv[2], 'wb').write(out)
    print(f"wrote {sys.argv[2]}  (opus300: CELT decoder in codec image {SEG}, .opus hooks)")
