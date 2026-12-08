#!/usr/bin/env python3
"""nanitec300: rcdri/nanitecfw2's nanitec mod (from maaraneasi/nanitecfw) ported to
SNOWSKY ECHO NANO V3.0.0 (NANOV300.IMG, 2026-11-30).

  python3 mods/nanitec300.py NANOV300.IMG OUT.IMG [--power] [--no-shuffle] [--date YYYYMMDD]
  python3 mods/nanitec300.py --recovery NANOV300.IMG OUT.IMG [--date YYYYMMDD]
  python3 mods/nanitec300.py --print-bytes        (regenerate PREBUILT, needs keystone)

What it changes (as nanitec does for V2.0.0, see mods/README.md):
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
  power     (--power) lower decode-core clocks, CPU sleeps between events with the
            screen on, wheel polled every 1 ms instead of 0.4 ms. Always on.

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


def power_sites():
    s = []
    def row(i, hz):
        return (0, CLOCK_ROWS + i * 0x1C + 4, None, struct.pack('<6I', 0, 0, 0, 0, hz, hz))
    for i in (5, 6, 7, 8, 9, 10, 11):
        s.append(row(i, 96000000))
    for i in (14, 15, 16):
        s.append(row(i, 192000000))
    for i in (19, 20):
        s.append(row(i, 240000000))
    s += [
        (0, 0x03064FCC, H('1820'), H('1f20')),            # main loop: 0x0306A204
        (0, 0x03064FD4, H('08d1'), H('08d0')),            #            0x0306A20C
        (0, 0x0306BC2C, H('4ff4c872'), H('4ff47a72')),    # wheel timer 400 -> 1000 us
        (1, 0x0307B378, H('4ff4c872'), H('4ff47a72')),
        (9, 0x0307D806, H('4ff4c872'), H('4ff47a72')),
        (33, 0x03083748, H('4ff4c872'), H('4ff47a72')),
    ]
    return s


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


def apply(raw, power=False, shuffle=True, date=DEFAULT_DATE):
    raw = bytearray(raw)
    check_stock(raw)
    sites = skip_sites() + about_sites() + screenoff_sites() + history_sites()
    if shuffle:
        sites += shuffle_sites()
    if power:
        sites += power_sites()
    apply_sites(raw, sites)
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
        print('}.items()}')
        return
    opts = {'power': False, 'shuffle': True}
    date, rec, pos = None, False, []
    it = iter(argv)
    for a in it:
        if a == '--power':
            opts['power'] = True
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
