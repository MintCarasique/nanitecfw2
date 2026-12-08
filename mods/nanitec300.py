#!/usr/bin/env python3
"""nanitec300: rcdri/nanitecfw2's nanitec mod (from maaraneasi/nanitecfw) ported to
SNOWSKY ECHO NANO V3.0.0 (NANOV300.IMG, 2026-11-30).

  python3 mods/nanitec300.py NANOV300.IMG OUT.IMG [--no-shuffle] [--date YYYYMMDD]
  python3 mods/nanitec300.py --recovery NANOV300.IMG OUT.IMG [--date YYYYMMDD]
  python3 mods/nanitec300.py --print-bytes        (regenerate PREBUILT, needs keystone)

What it changes:
  nanitec (rcdri/nanitecfw2's port of maaraneasi/nanitecfw, see mods/README.md)
  shuffle   main menu gets "Shuffle" (whole card, play mode shuffle, random song)
            and "Random Album" (random album in order from track 1); holding
            next/prev in library lists accelerates.
  skip      unsupported tracks are skipped without the popup; stop after 10 in a row.
  screenoff stock crash fix: keys with the screen off go to the music service only
            while it is in memory.
  about     About shows "3.0.0m".
  history   true shuffle: in shuffle order prev/next always walk V3.0.0's own shuffle
            history (a hidden permutation, mod33 0x030816E0), so next after prev
            replays the history instead of drawing a new track.

  navilib (upstream mods/navilib.py)
  titles    library lists show the TITLE tag instead of the file name (files without
            one keep their file name).
  albums    albums are keyed by ALBUM + ALBUMARTIST, so equal album names by different
            artists stay apart; ALBUM ARTIST / ALBUM_ARTIST accepted; the first ARTIST /
            ALBUMARTIST wins; "A; B" is listed under A; no song falls out of a list.
  cue       Music Settings > CUE sheets: Off (default, .cue files are ignored) / Stock.
  power     System Settings > Power saving: Off (default) / On: lower decode-core
            clocks, CPU sleeps between events with the screen on, wheel polled every
            1 ms instead of 0.4 ms.

Every patch site was located in V3.0.0 by matching the V2.0.0 instruction windows
(tools/reloc.py, 29/29 instructions at each site), and the stock bytes are checked
before writing. Only the standard library is needed: the assembled helpers are
included below (PREBUILT); with keystone-engine installed they are re-assembled
and must match.
"""
import os, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from rkfw import parse_header, parse_stage     # noqa: E402
import fwtool                                  # noqa: E402

VERSION = "3.0.0m"
STOCK_SHA256 = '5970e2653fc098c6e85601f1a5701140fe9c23c2e58a2d022af749c86e342780'
DEFAULT_DATE = '20261130'       # same day as stock V3.0.0 (equal dates are known to install)

# ---------------------------------------------------------------- V3.0.0 addresses
# (V2.0.0 value in the comment)
MSG_POST = 0x0306B9A0           # 0x0306B0D8
GET_KEY = 0x03063322            # 0x030632DA
DRAW_ICON = 0x03050A54          # 0x03050868
HIGHLIGHT = 0x0305082E          # 0x03050642
MM_CAVE = 0x0307A854            # 0x0307A6E0  mod21 dead "UNICODEXDIC" writer (mod21 moved +0x174)
MM_CAVE_END = 0x0307A98A        # 0x0307A816
# V3.0.0 quirk: mod21's msg 0x19A handler (0x0307AC12) does "bl 0x0307A898" into the middle of
# this function (V2.0.0 called an empty stub there), which runs "b 0x0307A95C" and the tail.
# Those stock bytes stay; our data sits in the two gaps around them.
MM_KEEP = (0x0307A898, 0x0307A89A)
MM_TAIL = 0x0307A95C
ICON_TABLE = MM_CAVE            # 7 words      0x0307A854..0x0307A870
ICON = MM_CAVE + 0x1C           # 40 bytes     ..0x0307A898
ALBUM_ICON = 0x0307A89C         # 40 bytes     ..0x0307A8C4
MENU_TABLE = 0x0307A8C4         # 7 x 8 bytes  ..0x0307A8FC
K2 = 0x0305EE58                 # 0x0305EE10  dead FAT routine in mod00 (+0x48)
K2_POOL = 0x0305EF48            # 0x0305EF00  live literal pool inside it: keep
K2_POOL_END = 0x0305EF64        # 0x0305EF1C
STRIP = K2
ROUTE = K2 + 0x3C
KEY = K2_POOL_END
SCREENOFF = 0x0305F06C          # 0x0305F024
KEY_END = 0x0305F0A4            # 0x0305F05C
K2_POOL_STOCK = 'b47e0703b87e0703747e0703807e0703787e0703f7ffff0f767e0703'
# free RAM: in V3.0.0 mod40 grew to 0x0309D168, so V2.0.0's 0x0309C1F0 is inside it.
# 0x0309D168..0x0309FFF0 is written by nothing (emulator: boot, library update, playback, browsing)
FLAG = 0x0309F800               # random album: second-step countdown
ACC = 0x0309F804                # scroll acceleration state (8 bytes)

MUSIC_TYPE = 0x0300C4AE         # 0x0300C36A  MusicTypeSelID
MENU_CURSOR = 0x0300E6F0        # 0x0300E600
SETTINGS = 0x0300C190           # 0x0300C04C  (+0x30 All Songs count, +0x6d play mode, +0x6f order)
BROWSER_CLEAR = 0x0300C5BE      # 0x0300C47A
ICON_STRIP = 0x030048E8         # 0x030048A8
TICKS = 0x0300C170              # 0x0300C02C
BROWSER_TITLE = 0x0300E7F4      # 0x0300E704
LIST_CURSOR = 0x0300EA58        # 0x0300E968
DISPATCH_OPEN = 0x0307AEEA      # 0x0307AD76
DISPATCH_MEDIA = 0x0307AEE0     # 0x0307AD6C
STR_SHUFFLE = 0x85              # 0x82  "Bluetooth Connecting..." (no Bluetooth on this player)
STR_ALBUM = 0x86                # 0x83  "Connection Successful"
STR_ALL_SONGS = 0x5A
STR_ALBUMS = 0x5C
STOCK_ICONS = (0x03072F63, 0x03072F13, 0x03072EC3, 0x03072EEB, 0x03072F3B)
MUSIC_SIG_AT, MUSIC_SIG = 0x03081D30, 0xF8C01348   # a word only mod33 has (mod40/mod63: 0)
CLOCK_ROWS = 0x03077674         # 0x03077500

ASM_ROUTE = f"""
    movw    r1, #{MUSIC_TYPE & 0xffff:#x}
    movt    r1, #{MUSIC_TYPE >> 16:#x}
    movw    r2, #{MENU_CURSOR & 0xffff:#x}
    movt    r2, #{MENU_CURSOR >> 16:#x}
    ldrh    r2, [r2]
    movw    r3, #{SETTINGS & 0xffff:#x}
    movt    r3, #{SETTINGS >> 16:#x}
    ldrh    r0, [r3, #0x30]
    cbz     r0, other
    cmp     r2, #5
    beq     shuf
    cmp     r2, #6
    bne     other
    movs    r0, #4
    strh    r0, [r1]
    movs    r0, #0
    strb    r0, [r3, #0x6f]
    ldrb    r0, [r3, #0x6d]
    and     r2, r0, #3
    cmp     r2, #3
    bne     keep
    and     r0, r0, #4
    orr     r0, r0, #2
    strb    r0, [r3, #0x6d]
keep:
    movs    r5, #{STR_ALBUM:#x}
    b       open
shuf:
    movs    r0, #1
    strh    r0, [r1]
    strb    r0, [r3, #0x6f]
    ldrb    r0, [r3, #0x6d]
    and     r0, r0, #4
    orr     r0, r0, #3
    strb    r0, [r3, #0x6d]
    movs    r5, #{STR_SHUFFLE:#x}
open:
    movw    r0, #0x113
    bl      {MSG_POST:#x}
    movw    r0, #0x114
    bl      {MSG_POST:#x}
    movw    r1, #{BROWSER_CLEAR & 0xffff:#x}
    movt    r1, #{BROWSER_CLEAR >> 16:#x}
    movs    r0, #0
    strb    r0, [r1]
    strh    r0, [sp]
    strh    r5, [sp, #2]
    mov     r1, sp
    movs    r0, #2
    b.w     {DISPATCH_OPEN:#x}
other:
    movs    r0, #0
    b.w     {DISPATCH_MEDIA:#x}
"""

ASM_STRIP = f"""
    push    {{r0, r1, r2, r3, r4, r5, r6, lr}}
    movw    r4, #{ICON_STRIP & 0xffff:#x}
    movt    r4, #{ICON_STRIP >> 16:#x}
    movs    r5, #3
loop:
    ldrb    r2, [r4, #0xa]
    adds    r2, r2, r5
    cmp     r2, #7
    bhs     next
    ldrsh.w r0, [r4, #2]
    movs    r3, #25
    mla     r0, r3, r5, r0
    ldrsh.w r1, [r4]
    movw    r3, #{ICON_TABLE & 0xffff:#x}
    movt    r3, #{ICON_TABLE >> 16:#x}
    bl      {DRAW_ICON:#x}
next:
    adds    r5, #1
    cmp     r5, #5
    blo     loop
    pop     {{r0, r1, r2, r3, r4, r5, r6, lr}}
    b.w     {HIGHLIGHT:#x}
"""

ASM_KEY = f"""
    push    {{r4, lr}}
    bl      {GET_KEY:#x}
    movw    r3, #{ACC & 0xffff:#x}
    movt    r3, #{ACC >> 16:#x}
    lsrs    r2, r0, #28
    cmp     r2, #3
    beq     rep
    cbnz    r0, reset
    ldrb    r2, [r3, #2]
    cbz     r2, keyok
    subs    r2, #1
    strb    r2, [r3, #2]
    ldr     r0, [r3, #4]
    b       edge
reset:
    movs    r2, #0
    strh    r2, [r3]
    strb    r2, [r3, #2]
    b       keyok
rep:
    ldrh    r2, [r3]
    adds    r2, #1
    strh    r2, [r3]
    str     r0, [r3, #4]
    movs    r1, #0
    cmp     r2, #9
    blo     setp
    movs    r1, #1
    cmp     r2, #28
    blo     setp
    movs    r1, #4
    cmp     r2, #56
    blo     setp
    movs    r1, #19
setp:
    strb    r1, [r3, #2]
    cmp     r2, #9
    blo     keyok
edge:
    movw    r1, #{LIST_CURSOR & 0xffff:#x}
    movt    r1, #{LIST_CURSOR >> 16:#x}
    ldrh    r2, [r1, #0xc]
    and     ip, r0, #0xff
    cmp.w   ip, #4
    bne     eup
    ldrh    ip, [r1]
    sub.w   ip, ip, #1
    cmp     r2, ip
    blo     keyok
    b       swallow
eup:
    cmp.w   ip, #8
    bne     keyok
    cbnz    r2, keyok
swallow:
    movs    r2, #0
    strb    r2, [r3, #2]
    movs    r0, #0
keyok:
    movw    r1, #{BROWSER_TITLE & 0xffff:#x}
    movt    r1, #{BROWSER_TITLE >> 16:#x}
    ldrh    r2, [r1]
    movw    r4, #{LIST_CURSOR & 0xffff:#x}
    movt    r4, #{LIST_CURSOR >> 16:#x}
    cmp     r2, #{STR_SHUFFLE:#x}
    beq     shuffle
    cmp     r2, #{STR_ALBUM:#x}
    beq     album
    movw    r3, #{FLAG & 0xffff:#x}
    movt    r3, #{FLAG >> 16:#x}
    ldrb    r2, [r3]
    cbz     r2, out
    subs    r2, #1
    strb    r2, [r3]
    ldrh    r2, [r4, #0xa]
    cmp     r2, #1
    bne     out
    movs    r2, #0
    strb    r2, [r3]
    strh    r2, [r4, #0xc]
    b       select
album:
    movs    r2, #{STR_ALBUMS:#x}
    strh    r2, [r1]
    mov.w   ip, #1
    b       pick
shuffle:
    movs    r2, #{STR_ALL_SONGS:#x}
    strh    r2, [r1]
    mov.w   ip, #0
pick:
    ldrh    r1, [r4]
    cbz     r1, out
    movw    r2, #{TICKS & 0xffff:#x}
    movt    r2, #{TICKS >> 16:#x}
    ldr     r0, [r2]
    movw    r2, #0xe018
    movt    r2, #0xe000
    ldr     r2, [r2]
    eor     r0, r0, r2
    eor     r0, r0, r0, lsr #16
    uxth    r0, r0
    muls    r0, r1, r0
    lsrs    r0, r0, #16
    strh    r0, [r4, #0xc]
    cmp.w   ip, #0
    beq     select
    movw    r3, #{FLAG & 0xffff:#x}
    movt    r3, #{FLAG >> 16:#x}
    movs    r2, #50
    strb    r2, [r3]
select:
    movs    r0, #0x40
    movt    r0, #0x4000
out:
    pop     {{r4, pc}}
"""

ASM_SCREENOFF = f"""
    ldrb    r0, [r7]
    cmp     r0, #1
    bne     done
    movw    r0, #{MUSIC_SIG_AT & 0xffff:#x}
    movt    r0, #{MUSIC_SIG_AT >> 16:#x}
    ldr     r0, [r0]
    movw    r1, #{MUSIC_SIG & 0xffff:#x}
    movt    r1, #{MUSIC_SIG >> 16:#x}
    cmp     r0, r1
done:
    bx      lr
"""

# 20x16, 1 bpp, page-major (byte (y>>3)*20 + x, bit y&7): the usual crossed-arrows shuffle
# sign, inside the stock icons' box (x 2..17, y 1..14) so the selection frame fits around it
#   ....................
#   ...............#....
#   ...............##...
#   ..###........#####..
#   .....#......#..##...
#   ......#....#...#....
#   .......#..#.........
#   ........##..........
#   ........##..........
#   .......#..#.........
#   ......#....#...#....
#   .....#......#..##...
#   ..###........#####..
#   ...............##...
#   ...............#....
#   ....................
ICON_BITS = bytes.fromhex('0000080808102040808040201008083e1c080000'
                          '0000101010080402010102040810107c38100000')
ALBUM_BITS = bytes.fromhex('c070180c04c66232129292123262c6040c1870c0'
                           '030e18302063464c484949484c46632030180e03')
ALBUM_STR = {
    0: "随机专辑", 1: "隨機專輯", 2: "Random Album", 3: "ランダムアルバム", 4: "랜덤 앨범",
    5: "Album au hasard", 6: "Zufallsalbum", 7: "Album casuale", 8: "Álbum aleatorio",
    9: "Álbum aleatório", 10: "Случайный альбом", 11: "Slumpat album", 12: "อัลบั้มสุ่ม",
    13: "Losowy album", 14: "Tilfældigt album", 15: "Willekeurig album", 16: "Τυχαίο άλμπουμ",
    17: "Náhodné album", 18: "Rastgele albüm", 19: "אלבום אקראי", 20: "ألبوم عشوائي",
}
SHUFFLE_STR = {
    0: "随机播放", 1: "隨機播放", 2: "Shuffle", 3: "シャッフル", 4: "셔플", 5: "Aléatoire",
    6: "Zufall", 7: "Casuale", 8: "Aleatorio", 9: "Aleatório", 10: "Случайно", 11: "Blanda",
    12: "สุ่ม", 13: "Losowo", 14: "Bland", 15: "Willekeurig", 16: "Τυχαία", 17: "Náhodně",
    18: "Karışık", 19: "ערבוב", 20: "عشوائي",
}
STR_STOCK_EN = {STR_SHUFFLE: 'Bluetooth Connecting', STR_ALBUM: 'Connection Successful'}
POWER_ROWS_STOCK = {5: 150, 6: 150, 7: 300, 8: 300, 9: 450, 10: 300, 11: 300,
                    14: 400, 15: 400, 16: 400, 19: 400, 20: 480}


def H(s):
    return bytes.fromhex(s.replace(' ', ''))


def keystone_asm(src, addr):
    try:
        from keystone import Ks, KS_ARCH_ARM, KS_MODE_THUMB
    except ImportError:
        return None
    enc, _ = Ks(KS_ARCH_ARM, KS_MODE_THUMB).asm(src, addr)
    return bytes(enc)


def asm(name, src, addr):
    """assemble with keystone if it is installed (and check it against PREBUILT), else use PREBUILT"""
    b = keystone_asm(src, addr)
    if b is None:
        return PREBUILT[name]
    if name in PREBUILT and PREBUILT[name] != b:
        raise SystemExit(f"{name}: keystone output differs from PREBUILT (run --print-bytes)")
    return b


ASM_BLOCKS = lambda: {
    'route': (ASM_ROUTE, ROUTE), 'strip': (ASM_STRIP, STRIP), 'key': (ASM_KEY, KEY),
    'screenoff': (ASM_SCREENOFF, SCREENOFF), 'b_route': (f'b.w {ROUTE:#x}', 0x0307AEDC),
}
# regenerated with --print-bytes
PREBUILT = {k: bytes.fromhex(v) for k, v in {
    'route': '4cf2ae41c0f200314ef2f062c0f2003212884cf29013c0f20033188ec8b3052a14d0062a35d104200880002083f86f0093f86d0000f00302032a05d100f0040040f0020083f86d0086250ce00120088083f86f0093f86d0000f0040040f0030083f86d00852540f213100cf04ffd40f214100cf04bfd4cf2be51c0f2003100200870adf80000adf80250694602201bf0e2bf00201bf0dabf',
    'strip': '7fb544f6e804c0f200340325a27a5219072a0cd2b4f90200192303fb0500b4f900104af65403c0f20733f1f7e7fd0135052debd3bde87f40f1f7cdbc',
    'key': '10b504f0dcf94ff60403c0f20933020f032a0ad028b99a7882b3013a9a70586814e000221a809a7028e01a8801321a8058600021092a06d301211c2a03d30421382a00d313219970092a17d34ef65821c0f200318a8900f0ff0cbcf1040f06d1b1f800c0acf1010c624507d303e0bcf1080f03d112b900229a7000204ef2f471c0f200310a884ef65824c0f20034852a15d0862a0ed04ff60003c0f209331a788ab3013a1a706289012a2cd100221a70a28125e05c220a804ff0010c03e05a220a804ff0000c2188e9b14cf27012c0f2003210684ef21802cef20002126880ea020080ea104080b24843000ca081bcf1000f05d04ff60003c0f2093332221a704020c4f2000010bd',
    'screenoff': '3878012809d141f63050c0f20830006841f24831cff6c00188427047',
    'b_route': 'e3f7dabf',
    'n_tie': '1e4c24681e4d6868044464022d682c44b8f8080004ebc027308904ebc026194da868b84207d0af603946174b4ff4807216481bf0abfbe868b04209d0ee603146114b03f580734ff4807210481bf09efb0d480024025b00f580731b5b9a4207d808d31ab10234b4f5807ff3d3012002e0022000e00020bde8f08700bf74c1000308e70003a8ce070300f9090301000300',
    'b_tie': 'd4f7d1b8',
    'n_key': '05f5807005f5c0617e2331f8022b22b120f8022b013bf8d10de0012220f8022b013b08d005f5a06131f8022b1ab120f8022b013bf8d100220280012070bd',
    'n_aa': '30b500230024934211d2c55c0133202df9d05f2df7d0a5f1610cbcf1190f98bf203d11f804c001346545ecd006e011f804c0bcf1000f01d1002030bd012030bd',
    'n_cut': '05f5a060002230f8121099b13b2903d001327f2af7d30de062b1531e30f81310202901d11a00f8d1002120f812100132042afad3fff7a4bf',
    'n_mv': '022d01d0062d04d1b0f800c0bcf1000f01d11bf0c3b87047',
    'n_title': '03880bb906f041ba7047',
    'n_restore': 'b4f86832acf86832237f67467047',
    'n_leaf': 'a0f20e1cbcf1010f0cd0bcf1020f09d0bcf1040f0ed0bcf1060f0bd0a0f580700e287047002c0cbf0220002085f868022bf0a3be85f869422bf09fbe',
    'n_cur': '202801d129f03ebf0b2806d197f8680202280cbf0020012006e00e2806d197f86902012818bf0020a081b18029f048bf',
    'n_cue_list': '4cf29010c0f2003090f86802022803d02cf47f0c4cf4803ccdf800c67047',
    'n_wfi': '09490978012901d01af0eab907480068c043c00f7047044a1278012a0cbf4ff47a724ff4c8727047f9c30003b0cb0003',
    'n_row': 'c4ebc4010d480078012815d10222601f062807d904220938022803d905220538012809d8064842430598104405900698104406900ef1560e704700bff9c30003006cdc02',
    'b_cut': 'd4f74eba',
    'b_cur': 'd6f70bb9',
}.items()}


def thumb_bl(src, dst):
    off = dst - (src + 4)
    s = (off >> 24) & 1
    j1 = (~((off >> 23) & 1) ^ s) & 1
    j2 = (~((off >> 22) & 1) ^ s) & 1
    return struct.pack('<HH', 0xF000 | (s << 10) | ((off >> 12) & 0x3FF),
                       0xD000 | (j1 << 13) | (j2 << 11) | ((off >> 1) & 0x7FF))


# ---------------------------------------------------------------- patch sets
def skip_sites():
    return [
        (33, 0x03083ABE, H('17d0'), H('00bf')),                               # 0x030840AA
        (33, 0x03083AD0, H('baf80010 8142 43d9'), H('0a28 45d2 00bf 00bf')),  # 0x030840BC
    ]


def shuffle_sites():
    route, strip, key = asm('route', ASM_ROUTE, ROUTE), asm('strip', ASM_STRIP, STRIP), asm('key', ASM_KEY, KEY)
    assert STRIP + len(strip) <= ROUTE and ROUTE + len(route) <= K2_POOL, (len(strip), len(route))
    assert K2_POOL_END <= KEY and KEY + len(key) <= SCREENOFF, len(key)
    icons = struct.pack('<7I', *STOCK_ICONS, ICON, ALBUM_ICON)
    assert len(ICON_BITS) == 40 and len(ALBUM_BITS) == 40
    assert ICON + 40 <= MM_KEEP[0] and MM_KEEP[1] <= ALBUM_ICON
    assert ALBUM_ICON + 40 <= MENU_TABLE and MENU_TABLE + 56 <= MM_TAIL
    stock_menu = H('0100000000000300 0101010000005800 0102020000000000 0103030000000100 010404000000ef00')
    menu = stock_menu + bytes([1, 5, 5, 0, 0, 0, STR_SHUFFLE, 0, 1, 6, 6, 0, 0, 0, STR_ALBUM, 0])
    assert len(menu) == 56
    return [
        (21, 0x0300E6C0, stock_menu, None),                   # the stock table's first 5 entries

        (21, 0x0307B59C, H('c0e60003'), struct.pack('<I', MENU_TABLE)),   # menu table literal
        (21, 0x0307B2C0, H('0428'), H('0628')),               # right key: wrap above 6
        (21, 0x0307B2AE, H('0a80'), H('0620')),               # left key on item 0: moveq r0,#6
        (21, 0x0307B2B0, H('00d0'), H('00bf')),
        (21, 0x0307B680, H('042a'), H('062a')),               # paint: sel+1 if sel < 6
        (21, 0x0307B6C2, H('032a'), H('052a')),               # paint: sel+2 if sel < 5
        (21, 0x0307B786, H('0428'), H('0628')),               # paint icons
        (21, 0x0307B7A0, H('0328'), H('0528')),
        (21, 0x0307AE89, H('36'), H('0b')),                   # dispatcher tbb: case 5 -> Media Library code
        (21, 0x0307AE8A, H('a9'), H('0b')),                   #   case 6 too
        (21, 0x0307B828, H('64410003'), struct.pack('<I', ICON_TABLE)),   # icon table literal
        (21, 0x0307AEDC, H('9649 0020'), asm('b_route', f'b.w {ROUTE:#x}', 0x0307AEDC)),
        (21, 0x0307B70C, H('d5f78ff8'), thumb_bl(0x0307B70C, STRIP)),
        (21, 0x0307B7C2, thumb_bl(0x0307B7C2, HIGHLIGHT), thumb_bl(0x0307B7C2, STRIP)),
        (21, MM_CAVE - 2, H('2de9f04fdff8'), None),                       # caves must be stock
        (0, K2 - 4, H('2de9ff4f'), None),
        (0, K2_POOL, H(K2_POOL_STOCK), None),
        (21, MM_KEEP[0], H('60e0'), None),                                # b 0x0307A95C stays
        (21, ICON_TABLE, None, icons + ICON_BITS),
        (21, ALBUM_ICON, None, ALBUM_BITS),
        (21, MENU_TABLE, None, menu),
        (0, ROUTE, None, route),
        (0, STRIP, None, strip),
        (0, KEY, None, key),
        (23, 0x0307CC7E, H('e6f750fb'), thumb_bl(0x0307CC7E, KEY)),       # browser key fetch
    ] + [('str', STR_SHUFFLE, lang, txt) for lang, txt in SHUFFLE_STR.items()] \
      + [('str', STR_ALBUM, lang, txt) for lang, txt in ALBUM_STR.items()]


# Resident next/prev (0x03060554), shuffle-order branch (0x030605B6): a prev right after a
# next took a V2.0.0-era shortcut, a two-entry "last tracks" memory (msg 0x1DE), that
# replays the previous track without moving the cursor of the shuffle history. The next
# "next" then found the cursor at the end and drew a new track, and a second "prev"
# returned the current track, which the anti-repeat check at 0x0306082A bumped to the
# following song number. Without the shortcut every step goes through the history.
def history_sites():
    return [
        (0, 0x030605C6, H('0128'), H('ff28')),    # next after prev: don't set the cycle counter to count
        (0, 0x030605DC, H('05d1'), H('05e0')),    # prev after next: bne -> b, no msg 0x1DE / counter reset
    ]


def screenoff_sites():
    code = asm('screenoff', ASM_SCREENOFF, SCREENOFF)
    assert SCREENOFF + len(code) <= KEY_END
    return [
        (0, SCREENOFF, H('a1f800a0'), None),
        (0, SCREENOFF, None, code),
        (0, 0x03063C5C, H('3878 0128'), thumb_bl(0x03063C5C, SCREENOFF)),  # 0x03063C14
        (33, MUSIC_SIG_AT, struct.pack('<I', MUSIC_SIG), None),
        (40, MUSIC_SIG_AT, H('00000000'), None),
        (63, MUSIC_SIG_AT, H('00000000'), None),
    ]


def about_sites():
    new = VERSION.encode('utf-16le')
    assert len(new) <= 14
    return [(32, 0x0307E5B4, '3.0.0'.encode('utf-16le') + b'\0' * 4, new + b'\0' * (16 - len(new)))]


# ---------------------------------------------------------------- navilib (V2.0.0 mods/navilib.py)
# The library and settings half of upstream's navilib, ported to V3.0.0:
#   - titles from the TITLE tag (the scanner overwrote them with the file name)
#   - albums keyed by ALBUM + ALBUMARTIST (+0x100 of each record), so equal album names by
#     different artists stay apart; "ALBUM ARTIST" / "ALBUM_ARTIST" accepted in Vorbis tags,
#     the first ARTIST / ALBUMARTIST wins, "A; B" is cut to "A" for the Artist list
#   - song-level sort keeps keys that start with NUL (no song falls out of the lists)
#   - Music Settings > CUE sheets (Off / Stock): Off makes .cue files invisible to the scanner
#   - System Settings > Power saving (Off / On): what --power used to build in, switchable
# The code lives in the unreferenced "All LRC Time Tags" dump in mod0 (V2 0x030512bc).
NAVI_CAVE = 0x030514A8          # 0x030512BC
NAVI_CAVE_END = 0x0305173C      # 0x03051550 (V2's string tail was used too; we stop short of it)
NAVI_CAVE_STOCK = '2de9f04fdff8ec91'
MEMCPY = 0x03057A02             # 0x030579BA
UTF8_COPY = 0x0306C6FC          # 0x0306D4A8  stock UTF-8 -> UTF-16 tag copy
MSG_TEST = 0x0306BA00           # 0x0306B138
MSG_BITS = 0x0300CBB0           # 0x0300CAC0
SET_EXIT = 0x0307D30E           # 0x0307D374  settings leaf dispatcher: common exit (saves if changed)
CUR_CASE_123 = 0x0307B454       # 0x0307B2F4  "current choice" case we displace (System Settings)
CUR_OUT = 0x0307B490            # 0x0307B330
CLOCK_NEXT_ROW = 0x0306B70A     # 0x0306AE42
TIE_CAVE = 0x03050540           # 0x03051650  strings of the unreferenced UMsg.c printf helpers
TIE_CAVE_END = 0x030505F0       # 0x03051700  (0x0305053C..0x03050540 is a live literal pool: untouched)
DB_BASE = 0x0300C174            # 0x0300C030  sector of the song records
FIELD = 0x0300E708              # 0x0300E5DC  index builder: +0 field offset, +4 sector offset
DB_READ = 0x0306BCCC            # 0x0306B404  read(0x30001, byte address, length, buffer)
CMP_CACHE = 0x0307CEA8          # 0x0307B5B0  +8/+0xc: last field read for each side (the builder
                                #             still resets them to -1 for every level)
CMP_EQUAL = 0x0307C39A          # mod40 compare: "pop {..., pc}" with r0 = 1 (first 4 units equal)
TIE_BUF = 0x0309F900            # 2 x 0x100 bytes of free RAM (nanitec flags at 0x0309F800)
CUE_OFF, PWR_OFF = 0x268, 0x269 # settings struct (saved 0x2d8 bytes; 0x25b..0x2d1 unused, as in V2)

ASM_NAVI = {}
ASM_NAVI['key'] = """
    add.w   r0, r5, #0x100
    add.w   r1, r5, #0x600
    movs    r3, #0x7e
album_loop:
    ldrh    r2, [r1], #2
    cbz     r2, separator
    strh    r2, [r0], #2
    subs    r3, #1
    bne     album_loop
    b       done
separator:
    movs    r2, #1
    strh    r2, [r0], #2
    subs    r3, #1
    beq     done
    add.w   r1, r5, #0x500
artist_loop:
    ldrh    r2, [r1], #2
    cbz     r2, done
    strh    r2, [r0], #2
    subs    r3, #1
    bne     artist_loop
done:
    movs    r2, #0
    strh    r2, [r0]
    movs    r0, #1
    pop     {r4, r5, r6, pc}
"""
ASM_NAVI['aa'] = """
    push    {r4, r5, lr}
    movs    r3, #0
    movs    r4, #0
aa_loop:
    cmp     r3, r2
    bhs     aa_end
    ldrb    r5, [r0, r3]
    adds    r3, #1
    cmp     r5, #0x20
    beq     aa_loop
    cmp     r5, #0x5f
    beq     aa_loop
    sub.w   ip, r5, #0x61
    cmp.w   ip, #0x19
    it      ls
    subls   r5, #0x20
    ldrb    ip, [r1, r4]
    adds    r4, #1
    cmp     r5, ip
    beq     aa_loop
    b       aa_fail
aa_end:
    ldrb    ip, [r1, r4]
    cmp.w   ip, #0
    bne     aa_fail
    movs    r0, #0
    pop     {r4, r5, pc}
aa_fail:
    movs    r0, #1
    pop     {r4, r5, pc}
"""
ASM_NAVI['cut'] = """
    add.w   r0, r5, #0x500
    movs    r2, #0
cut_loop:
    ldrh.w  r1, [r0, r2, lsl #1]
    cbz     r1, cut_done
    cmp     r1, #0x3b
    beq     cut_here
    adds    r2, #1
    cmp     r2, #0x7f
    blo     cut_loop
    b       cut_done
cut_here:
    cbz     r2, cut_done
trim:
    subs    r3, r2, #1
    ldrh.w  r1, [r0, r3, lsl #1]
    cmp     r1, #0x20
    bne     term
    movs    r2, r3
    bne     trim
term:
    movs    r1, #0
nul_fill:
    strh.w  r1, [r0, r2, lsl #1]
    adds    r2, #1
    cmp     r2, #4
    blo     nul_fill
cut_done:
    b.w     {key:#x}
"""
ASM_NAVI['mv'] = f"""
    cmp     r5, #2
    beq     mv_chk
    cmp     r5, #6
    bne     mv_go
mv_chk:
    ldrh    ip, [r0]
    cmp.w   ip, #0
    bne     mv_skip
mv_go:
    b.w     {UTF8_COPY:#x}
mv_skip:
    bx      lr
"""
# scanner: the call that copies the file name over the parsed title; copy only if it is empty
ASM_NAVI['title'] = f"""
    ldrh    r3, [r0]
    cbnz    r3, keep
    b.w     {MEMCPY:#x}
keep:
    bx      lr
"""
# boot: the SAVE-block loader copies known fields one by one (r4 saved block, ip settings)
ASM_NAVI['restore'] = f"""
    ldrh.w  r3, [r4, #{CUE_OFF:#x}]
    strh.w  r3, [ip, #{CUE_OFF:#x}]
    ldrb    r3, [r4, #0x1c]
    mov     r7, ip
    bx      lr
"""
# settings leaf dispatcher (mod32 0x0307D090: r0 = node id, r4 = chosen index, r5 = settings).
# V3.0.0 dispatches with compare chains; ids 0x10e..0x125 take the "id - 0x100 < 14" test,
# which we replace (and redo for every other id).
ASM_NAVI['leaf'] = f"""
    subw    ip, r0, #0x10e
    cmp.w   ip, #1
    beq     cue
    cmp.w   ip, #2
    beq     cue
    cmp.w   ip, #4
    beq     pwr
    cmp.w   ip, #6
    beq     pwr
    sub.w   r0, r0, #0x100
    cmp     r0, #0xe
    bx      lr
cue:
    cmp     r4, #0
    ite     eq
    moveq   r0, #2
    movne   r0, #0
    strb.w  r0, [r5, #{CUE_OFF:#x}]
    b.w     {SET_EXIT:#x}
pwr:
    strb.w  r4, [r5, #{PWR_OFF:#x}]
    b.w     {SET_EXIT:#x}
"""
# "current choice" switch (mod32 0x0307B3AA: r5 = node id, r0 = id - 0x103, r1 = 0xff,
# r7 = settings); replaces "cmp r0, #0x20; beq 0x0307B454"
ASM_NAVI['cur'] = f"""
    cmp     r0, #0x20
    bne     not_123
    b.w     {CUR_CASE_123:#x}
not_123:
    cmp     r0, #0xb
    bne     not_cue
    ldrb.w  r0, [r7, #{CUE_OFF:#x}]
    cmp     r0, #2
    ite     eq
    moveq   r0, #0
    movne   r0, #1
    b       show
not_cue:
    cmp     r0, #0xe
    bne     out
    ldrb.w  r0, [r7, #{PWR_OFF:#x}]
    cmp     r0, #1
    it      ne
    movne   r0, #0
show:
    strh    r0, [r4, #0xc]
    strh    r1, [r6, #4]
out:
    b.w     {CUR_OUT:#x}
"""
# scanner start: the extension list "MP1...DSFCUE" is copied to the stack; ip = "SFCU".
# Off: "C" -> 0x01, so no .cue file matches (pre-pass and walk alike).
ASM_NAVI['cue_list'] = f"""
    movw    r0, #{SETTINGS & 0xffff:#x}
    movt    r0, #{SETTINGS >> 16:#x}
    ldrb.w  r0, [r0, #{CUE_OFF:#x}]
    cmp     r0, #2
    beq     keep
    bic     ip, ip, #0xff0000
    orr     ip, ip, #0x10000
keep:
    str.w   ip, [sp, #0x600]
    bx      lr
"""
# main loop: replaces "bl MSG_TEST" (test msg 0x18). On: sleep on every pass unless msg 0x1f.
# wheel: replaces "mov.w r2, #400" at the four wheel-timer setup sites.
ASM_NAVI['wfi'] = f"""
    ldr     r1, pwr_byte
    ldrb    r1, [r1]
    cmp     r1, #1
    beq     on
    b.w     {MSG_TEST:#x}
on:
    ldr     r0, msgs
    ldr     r0, [r0]
    mvns    r0, r0
    lsrs    r0, r0, #31
    bx      lr
wheel:
    ldr     r2, pwr_byte
    ldrb    r2, [r2]
    cmp     r2, #1
    ite     eq
    moveq.w r2, #1000
    movne.w r2, #400
    bx      lr
    .align 2
pwr_byte:
    .word   {SETTINGS + PWR_OFF:#x}
msgs:
    .word   {MSG_BITS:#x}
"""
WHEEL_OFF = 0x16
# clock sum loop: replaces "rsb r1, r4, r4, lsl #3" (r4 = row). On, for the codec rows: add
# B core and B bus to the sums ourselves and skip the row.
ASM_NAVI['row'] = f"""
    rsb     r1, r4, r4, lsl #3
    ldr     r0, pwr_byte2
    ldrb    r0, [r0]
    cmp     r0, #1
    bne     out
    movs    r2, #2
    subs    r0, r4, #5
    cmp     r0, #6
    bls     hit
    movs    r2, #4
    subs    r0, #9
    cmp     r0, #2
    bls     hit
    movs    r2, #5
    subs    r0, #5
    cmp     r0, #1
    bhi     out
hit:
    ldr     r0, mhz48
    muls    r2, r0
    ldr     r0, [sp, #0x14]
    add     r0, r2
    str     r0, [sp, #0x14]
    ldr     r0, [sp, #0x18]
    add     r0, r2
    str     r0, [sp, #0x18]
    add.w   lr, lr, #{CLOCK_NEXT_ROW - 0x0306B6B4:#x}
out:
    bx      lr
    .align 2
pwr_byte2:
    .word   {SETTINGS + PWR_OFF:#x}
mhz48:
    .word   48000000
"""
# V3.0.0's index compare (mod40 0x0307C270) is a new natural-order compare of the first 4
# UTF-16 units only; V2.0.0's read both full fields from the database when those were equal.
# Without that, everything that starts alike groups together (stock V3.0.0 lists "Artist A"
# and "Artist B" as one artist), and the album key ("albumalbum artist") can't work.
# This puts the full compare back (case-sensitive, up to the NUL, like V2.0.0).
ASM_TIE = f"""
    ldr     r4, db_base
    ldr     r4, [r4]
    ldr     r5, field
    ldr     r0, [r5, #4]
    add     r4, r0
    lsls    r4, r4, #9
    ldr     r5, [r5]
    add     r4, r5
    ldrh.w  r0, [r8, #8]
    add.w   r7, r4, r0, lsl #11
    ldrh    r0, [r6, #8]
    add.w   r6, r4, r0, lsl #11
    ldr     r5, cache
    ldr     r0, [r5, #8]
    cmp     r0, r7
    beq     have_a
    str     r7, [r5, #8]
    mov     r1, r7
    ldr     r3, buf
    mov.w   r2, #0x100
    ldr     r0, dev
    bl      {DB_READ:#x}
have_a:
    ldr     r0, [r5, #0xc]
    cmp     r0, r6
    beq     have_b
    str     r6, [r5, #0xc]
    mov     r1, r6
    ldr     r3, buf
    add.w   r3, r3, #0x100
    mov.w   r2, #0x100
    ldr     r0, dev
    bl      {DB_READ:#x}
have_b:
    ldr     r0, buf
    movs    r4, #0
tie_loop:
    ldrh    r2, [r0, r4]
    add.w   r3, r0, #0x100
    ldrh    r3, [r3, r4]
    cmp     r2, r3
    bhi     tie_gt
    blo     tie_lt
    cbz     r2, tie_eq
    adds    r4, #2
    cmp.w   r4, #0x100
    blo     tie_loop
tie_eq:
    movs    r0, #1
    b       tie_out
tie_gt:
    movs    r0, #2
    b       tie_out
tie_lt:
    movs    r0, #0
tie_out:
    pop.w   {{r4, r5, r6, r7, r8, sb, sl, pc}}
    .align 2
db_base:
    .word   {DB_BASE:#x}
field:
    .word   {FIELD:#x}
cache:
    .word   {CMP_CACHE:#x}
buf:
    .word   {TIE_BUF:#x}
dev:
    .word   0x30001
"""

NAVI_ORDER = ('key', 'aa', 'cut', 'mv', 'title', 'restore', 'leaf', 'cur', 'cue_list', 'wfi', 'row')


def navi_layout():
    """place the blocks one after another (4-aligned) in the cave; returns {name: (addr, bytes)}"""
    out, at = {}, NAVI_CAVE
    for name in NAVI_ORDER:
        src = ASM_NAVI[name]
        if name == 'cut':
            src = src.replace('{key:#x}', f"{out['key'][0]:#x}")
        pre = 'n_' + name                        # PREBUILT key (nanitec has a 'key' block too)
        n = len(PREBUILT[pre]) if pre in PREBUILT else len(keystone_asm(src, at))
        out[name] = (at, asm(pre, src, at))
        assert len(out[name][1]) == n
        at = (at + n + 3) & ~3
    assert at <= NAVI_CAVE_END, hex(at)
    w = out['wfi'][1]
    assert w[WHEEL_OFF - 2:WHEEL_OFF] == H('7047') and w[WHEEL_OFF + 1] == 0x4a, w.hex()
    return out


def navilib_sites():
    L = navi_layout()
    A = {k: v[0] for k, v in L.items()}
    bl = lambda at, tgt: thumb_bl(at, tgt)
    s = [(0, NAVI_CAVE, H(NAVI_CAVE_STOCK), None),
         (0, 0x0305172C, b'LRC Time Tags ===', None)]           # the dump's string, past the cave end
    s += [(0, a, None, b) for a, b in L.values()]
    tie = asm('n_tie', ASM_TIE, TIE_CAVE)
    assert TIE_CAVE + len(tie) <= TIE_CAVE_END, len(tie)
    s += [(0, TIE_CAVE, H('b42e0703'), None),                    # cave still stock (a string pointer)
          (0, TIE_CAVE, None, tie),
          (40, CMP_EQUAL - 8, H('0029 18bf 0120 d4d0 bde8f087'), None),
          (40, CMP_EQUAL, H('bde8f087'), asm('b_tie', f"b.w {TIE_CAVE:#x}", CMP_EQUAL))]
    s += [
        # mod39 scanner: "title = file name" -> only if the tag gave no title    0x0307C238
        (39, 0x0307DAAA, H('4ff48072 2146 04f58070'), None),
        (39, 0x0307DAB4, bl(0x0307DAB4, MEMCPY), bl(0x0307DAB4, A['title'])),
        # mod39 record serialiser epilogue -> cut "A; B", then write the album key  0x0307B80C
        (39, 0x0307D088, H('012070bd'), asm('b_cut', f"b.w {A['cut']:#x}", 0x0307D088)),
        # mod40 index builder: album level of Album / Artist / Genre views +0x600 -> +0x100
        (40, 0x0307CBEC, H('4ff4c060'), H('4ff48070')),           # 0x0307B32C
        (40, 0x0307CC1C, H('4ff4c060'), H('4ff48070')),           # 0x0307B35C
        (40, 0x0307CC50, H('4ff4c060'), H('4ff48070')),           # 0x0307B390
        # mod40 song-level sort: emit bucket 0 too                               0x0307AE6A
        (40, 0x0307C726, H('2dd0'), H('00d0')),
        # mod0 Vorbis comments: ALBUMARTIST compare, value copy                  0x0306F09C / 0x0306F1D4
        (0, 0x0306E2F0, H('e9f70bfc'), bl(0x0306E2F0, A['aa'])),
        (0, 0x0306E428, bl(0x0306E428, UTF8_COPY), bl(0x0306E428, A['mv'])),
        # mod1 settings restore at boot                                         0x0307AA92
        (1, 0x0307AC7A, H('237f 6746 8cf81c30'), bl(0x0307AC7A, A['restore'])),
        # mod32 leaf dispatcher, "id - 0x100 < 14" test (bhs at 0x0307D0F8 stays)
        (32, 0x0307D0F2, H('a0f58070 0e28 27d2'), bl(0x0307D0F2, A['leaf']) + H('00bf')),
        # mod32 current choice: "cmp r0, #0x20; beq" (the "b 0x0307B490" after it stays)
        (32, 0x0307B3B6, H('2028 4cd0 69e0'), asm('b_cur', f"b.w {A['cur']:#x}", 0x0307B3B6)),
        # mod39 scanner start: extension list                                    0x0307B960
        (39, 0x0307D1DC, H('cdf800c6'), bl(0x0307D1DC, A['cue_list'])),
        # Power saving: main loop, clock rows, wheel timer
        (0, 0x03064FCE, bl(0x03064FCE, MSG_TEST), bl(0x03064FCE, A['wfi'])),      # 0x0306A206
        (0, 0x0306B6B0, H('c4ebc401'), bl(0x0306B6B0, A['row'])),                # 0x0306ADE8
        (32, SETTINGS_SIZE_AT, H('4ff43672'), None),                              # still 0x2d8 bytes
    ]
    for seg, at in ((0, 0x0306BC2C), (1, 0x0307B378), (9, 0x0307D806), (33, 0x03083748)):
        s.append((seg, at, H('4ff4c872'), bl(at, A['wfi'] + WHEEL_OFF)))
    return s


SETTINGS_SIZE_AT = 0x0307D328   # mod32 exit: mov.w r2, #0x2d8 (copy of the settings it compares)

PWR_STR = {0: ('省电模式', '关闭', '开启'), 1: ('省電模式', '關閉', '開啟'), 3: ('省電力モード', 'オフ', 'オン')}
PWR_STR_EN = ('Power saving', 'Off', 'On')
CUE_STR = {0: ('CUE 文件', '原厂', '关闭'), 1: ('CUE 檔案', '原廠', '關閉'), 3: ('CUEシート', '標準', 'オフ')}
CUE_STR_EN = ('CUE sheets', 'Stock', 'Off')


def navilib_menu(raw):
    """Music Settings gets "CUE sheets" (nodes 0x10e/0x10f/0x110, the hidden FM Settings
    subtree), System Settings "Power saving" (0x111/0x112 and Record Settings' first leaf 0x114).
    Node header u16s: id, parent, index, first child, prev, next, action, child count, children."""
    off, langs = strings(raw)
    F = 0xffff
    nodes = {
        0x10e: [0x10e, 0xf0, 6, 0x10f, 0x10b, F, F, 2, 0x10f, 0x110],
        0x10f: [0x10f, 0x10e, 0, F, F, 0x110, 0x17, 0],
        0x110: [0x110, 0x10e, 1, F, 0x10f, F, 0x18, 0],
        0x111: [0x111, 0x123, 9, 0x112, 0x160, F, F, 2, 0x112, 0x114],
        0x112: [0x112, 0x111, 0, F, F, 0x114, 0x1a, 0],
        0x114: [0x114, 0x111, 1, F, 0x112, F, 0x1b, 0],
    }
    for li, (lo, recs) in enumerate(langs):
        rec = lambda i: off + lo + i * fwtool.STR_REC
        h = lambda i: list(struct.unpack_from('<29H', raw, rec(i)))
        ms, gain, st, last = h(0xf0), h(0x10b), h(0x123), h(0x160)
        assert ms[:3] == [0xf0, 0xef, 0] and ms[7] == 6 and ms[8:14] == [0xf1, 0xfa, 0x103, 0x109, 0x10a, 0x10b] \
            and ms[14] == F, (li, ms)
        assert gain[:3] == [0x10b, 0xf0, 5] and gain[5] == F, (li, gain)
        assert st[:3] == [0x123, 0xef, 3] and st[7] == 9 and st[16] == 0x160 and st[17] == F, (li, st)
        assert last[:3] == [0x160, 0x123, 8] and last[5] == F, (li, last)
        # the root (0xef) still lists 0x10e and 0x113 as children, but the player never shows
        # FM / Record Settings (upstream reuses the same nodes on V2.0.0)
        assert h(0x10e)[:2] == [0x10e, 0xef] and h(0x10f)[:2] == [0x10f, 0x10e] and h(0x112)[:2] == [0x112, 0x10e] \
            and h(0x114)[:2] == [0x114, 0x113], li
        ms[7], ms[14] = 7, 0x10e
        gain[5] = 0x10e
        st[7], st[17] = 10, 0x111
        last[5] = 0x111
        for i, v in ((0xf0, ms), (0x10b, gain), (0x123, st), (0x160, last)):
            struct.pack_into('<29H', raw, rec(i), *v)
        for i, v in nodes.items():
            struct.pack_into('<29H', raw, rec(i), *(v + [F] * (29 - len(v))))
        texts = list(zip((0x10e, 0x10f, 0x110), CUE_STR.get(li, CUE_STR_EN)))
        texts += zip((0x111, 0x112, 0x114), PWR_STR.get(li, PWR_STR_EN))
        for i, txt in texts:
            enc = txt.encode('utf-16le')
            raw[rec(i) + 58:rec(i) + 258] = enc + bytes(200 - len(enc))


# ---------------------------------------------------------------- image helpers
def seg_offset(raw, seg, addr, n):
    hdr = parse_header(bytes(raw))
    o, s = hdr['stage'][3]
    base, segs = parse_stage(bytes(raw[o:o + s]))
    sg = segs[seg]
    for pa, va, sz in ((sg['code_pa'], sg['code_va'], sg['code_sz']),
                       (sg['data_pa'], sg['data_va'], sg['data_sz'])):
        if pa <= addr and addr + n <= pa + sz:
            return o + va - base + addr - pa
    raise SystemExit(f"seg{seg} {addr:#x}+{n}: not inside the segment")


def strings(raw):
    hdr = parse_header(bytes(raw))
    off, size = hdr['strtbl'][0]
    return off, fwtool.parse_strings(bytes(raw[off:off + size]))


def set_string(raw, idx, lang, text):
    off, langs = strings(raw)
    lo, recs = langs[lang]
    assert idx < len(recs)
    ro = off + lo + idx * fwtool.STR_REC + 58
    enc = text.encode('utf-16le')
    assert len(text) <= fwtool.STR_MAXCH
    raw[ro:ro + 200] = enc + b'\0' * (200 - len(enc))


def set_date(raw, yyyymmdd):
    y, m, d = yyyymmdd[:4], yyyymmdd[4:6], yyyymmdd[6:8]
    raw[0:4] = bytes([int(y[2:], 16), int(y[:2], 16), int(d, 16), int(m, 16)])


def apply_sites(raw, sites):
    for seg, addr, old, new in sites:
        if seg == 'str':
            set_string(raw, addr, old, new)
            continue
        n = len(new) if new is not None else len(old)
        off = seg_offset(raw, seg, addr, n)
        if old is not None and raw[off:off + len(old)] != old:
            raise SystemExit(f"seg{seg} {addr:#x}: unexpected bytes {raw[off:off + len(old)].hex()} "
                             f"(expected {old.hex()}; this mod is for ECHO NANO V3.0.0 only, applied once)")
        if new is not None:
            raw[off:off + len(new)] = new


def check_stock(raw):
    import hashlib
    if hashlib.sha256(bytes(raw)).hexdigest() != STOCK_SHA256:
        raise SystemExit("input is not the official V3.0.0 NANOV300.IMG")
    _, langs = strings(raw)
    for idx, txt in STR_STOCK_EN.items():
        if not langs[2][1][idx].startswith(txt):
            raise SystemExit(f"string {idx:#x} is {langs[2][1][idx]!r}, expected {txt!r}")
    off = seg_offset(raw, 0, CLOCK_ROWS, 36 * 0x1C)
    for i, mhz in POWER_ROWS_STOCK.items():
        r = struct.unpack_from('<7I', raw, off + i * 0x1C)
        if r[0] != i or r[5] != mhz * 1000000:
            raise SystemExit(f"clock row {i}: unexpected {r}")


def apply(raw, shuffle=True, date=DEFAULT_DATE):
    raw = bytearray(raw)
    check_stock(raw)
    sites = skip_sites() + about_sites() + screenoff_sites() + history_sites() + navilib_sites()
    if shuffle:
        sites += shuffle_sites()
    apply_sites(raw, sites)
    navilib_menu(raw)
    set_date(raw, date)
    size = parse_header(bytes(raw))['size']
    return fwtool.finalize(bytes(raw[:size]))


def recovery(raw, date=DEFAULT_DATE):
    raw = bytearray(raw)
    check_stock(raw)
    set_date(raw, date)
    size = parse_header(bytes(raw))['size']
    return fwtool.finalize(bytes(raw[:size]))


def main(argv):
    if argv[:1] == ['--print-bytes']:
        print('PREBUILT = {k: bytes.fromhex(v) for k, v in {')
        for k, (src, addr) in ASM_BLOCKS().items():
            b = keystone_asm(src, addr)
            if b is None:
                raise SystemExit('pip install keystone-engine')
            print(f"    '{k}': '{b.hex()}',")
        for k, (at, b) in navi_layout().items():
            print(f"    'n_{k}': '{b.hex()}',")
        A = {k: v[0] for k, v in navi_layout().items()}
        print(f"    'n_tie': '{keystone_asm(ASM_TIE, TIE_CAVE).hex()}',")
        for k, src, at in (('b_tie', f"b.w {TIE_CAVE:#x}", CMP_EQUAL), ('b_cut', f"b.w {A['cut']:#x}", 0x0307D088), ('b_cur', f"b.w {A['cur']:#x}", 0x0307B3B6)):
            print(f"    '{k}': '{keystone_asm(src, at).hex()}',")
        print('}.items()}')
        return
    opts = {'shuffle': True}
    date, rec, pos = None, False, []
    it = iter(argv)
    for a in it:
        if a == '--power':
            raise SystemExit('--power is gone: Power saving is a switch in System Settings now')
        elif a == '--no-shuffle':
            opts['shuffle'] = False
        elif a == '--recovery':
            rec = True
        elif a == '--date':
            date = next(it)
        else:
            pos.append(a)
    if len(pos) != 2:
        raise SystemExit(__doc__)
    raw = open(pos[0], 'rb').read()
    out = recovery(raw, date or DEFAULT_DATE) if rec else apply(raw, date=date or DEFAULT_DATE, **opts)
    open(pos[1], 'wb').write(out)
    print(f"wrote {pos[1]}  (dated {parse_header(out)['date']})")


if __name__ == '__main__':
    main(sys.argv[1:])
