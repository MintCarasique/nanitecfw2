#!/usr/bin/env python3
"""turbo300: faster library refresh and boot for ECHO NANO V3.0.0.

  python3 mods/turbo300.py IN.IMG OUT.IMG
  python3 mods/turbo300.py --print-bytes          (regenerate PREBUILT, needs keystone)

IN.IMG: the official V3.0.0 NANOV300.IMG or nanitec300's output (no overlap).

Same idea as mods/turbo.py for V2.0.0, rewritten in assembly for V3.0.0:

1. Library refresh sector cache. During "Update media library" single-sector
   reads (internal flash card_read and the SD slot-0 wrapper) go through an
   18-entry LRU cache in RAM nothing uses in V3.0.0; both card-write paths drop
   overlapping entries first. The cache is armed by the refresh driver (mod5),
   only used while the "updating media library" window (0x0D) is on screen,
   and switched off when the refresh ends.
   V2.0.0's turbo had 28 entries at 0x0309C000; V3.0.0's larger mod40 covers
   that RAM, the free part is 0x0309D168..0x0309F800 (nanitec300 uses
   0x0309F800..), see docs/V300.md.
2. Boot logo animation: 10 ms per frame instead of 25 ms.

The code sits over four unreferenced framebuffer/glyph dump routines in mod00
(0x03051876..0x03051A22; V2.0.0's 0x030517F0..0x0305199A, where navilib and
turbo lived too).
"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
sys.path.insert(0, HERE)
from rkfw import parse_header                                   # noqa: E402
import fwtool                                                   # noqa: E402
from nanitec300 import H, keystone_asm, apply_sites, thumb_bl   # noqa: E402

CAVE = 0x03051878            # dumpers start at 0x03051876 (push.w at a 2-aligned address)
CAVE_END = 0x03051A22
CAVE_STOCK = '2de9f0418046'  # at 0x03051876

ST = 0x0309D200              # +0 armed (1), +8 clock, +0x10 NENT x {lba, stamp (0 = empty), key}
DATA = 0x0309D300            # NENT x 512 bytes -> 0x0309F700
NENT = 18
assert DATA + NENT * 512 <= 0x0309F800 and ST + 0x10 + NENT * 12 <= DATA

MEMCPY = 0x03057A02          # memcpy(dst, src, n)                       V2.0.0 0x030579BA
PROGRESS = 0x0307A768        # mod5 refresh progress(step)               V2.0.0 0x0307A5F4
WINDOW = 0x03004A84          # current window id, 0x0D = updating library V2.0.0 0x03004A74
READ = 0x03061242            # card_read(slot, lba, n, buf), internal flash      V2.0.0 0x03061596
READ0 = 0x03061396           # slot-0 read wrapper (x, lba, n, buf), SD card     V2.0.0 0x030616EA
WRITE = 0x03063074           # card write(slot, lba, n, buf)                     V2.0.0 0x030630C4
WRITE0 = 0x030630C4          # slot-0 write wrapper                              V2.0.0 0x03063114
BEGIN_AT = 0x0307A7DA        # mod5 refresh driver: first progress(0)            V2.0.0 0x0307A65E
END_AT = 0x0307A854          # mod5: last progress(3)                            V2.0.0 0x0307A6BA
LOGO_AT = 0x0305063C         # boot logo: movs r0, #25 (ms per frame)            V2.0.0 0x03050450


def mw(reg, v):
    return f"movw {reg}, #{v & 0xffff:#x}\n    movt {reg}, #{v >> 16:#x}"


# the code starts with an entry table: the hooks branch to CAVE + 4 * i
ENTRIES = ('cache_read', 'cache_read0', 'cache_write', 'cache_write0', 'cache_begin', 'cache_end')

ASM = f"""
    b.w     cache_read
    b.w     cache_read0
    b.w     cache_write
    b.w     cache_write0
    b.w     cache_begin
    b.w     cache_end
cache_read:
    push.w  {{r4, r5, r6, r7, r8, sb, sl, lr}}
    mov     r4, r0
    movs    r5, #0
    b       common
cache_read0:
    push.w  {{r4, r5, r6, r7, r8, sb, sl, lr}}
    movs    r4, #0
    movs    r5, #1
common:
    mov     r6, r0
    mov     r7, r1
    mov     r8, r3
    cmp     r2, #1
    bne     direct
    {mw('r0', ST)}
    ldr     r1, [r0]
    cmp     r1, #1
    bne     direct1
    {mw('r1', WINDOW)}
    ldrb    r1, [r1]
    cmp     r1, #0xd
    bne     direct1
    adds    r0, #0x10
    movs    r1, #0
    movs    r2, #0
    mov.w   r3, #-1
lp:
    ldr     ip, [r0, #4]
    cmp.w   ip, #0
    beq     age
    ldr     lr, [r0]
    cmp     lr, r7
    bne     age
    ldr     lr, [r0, #8]
    cmp     lr, r4
    beq     hit
age:
    cmp     ip, r3
    bhs     nx
    mov     r3, ip
    mov     r2, r1
nx:
    adds    r0, #12
    adds    r1, #1
    cmp     r1, #{NENT}
    blo     lp
    mov     sb, r2
    movs    r2, #1
    bl      dev
    cbnz    r0, out
    {mw('r0', DATA)}
    add.w   r0, r0, sb, lsl #9
    mov     r1, r8
    mov.w   r2, #0x200
    bl      {MEMCPY:#x}
    {mw('r0', ST)}
    ldr     r1, [r0, #8]
    adds    r1, #1
    str     r1, [r0, #8]
    movs    r2, #12
    mla     r3, sb, r2, r0
    str     r7, [r3, #0x10]
    str     r1, [r3, #0x14]
    str     r4, [r3, #0x18]
    movs    r0, #0
out:
    pop.w   {{r4, r5, r6, r7, r8, sb, sl, pc}}
hit:
    {mw('r2', ST)}
    ldr     r3, [r2, #8]
    adds    r3, #1
    str     r3, [r2, #8]
    str     r3, [r0, #4]
    {mw('r0', DATA)}
    add.w   r1, r0, r1, lsl #9
    mov     r0, r8
    mov.w   r2, #0x200
    bl      {MEMCPY:#x}
    movs    r0, #0
    pop.w   {{r4, r5, r6, r7, r8, sb, sl, pc}}
direct1:
    movs    r2, #1
direct:
    bl      dev
    pop.w   {{r4, r5, r6, r7, r8, sb, sl, pc}}
dev:
    mov     r0, r6
    mov     r1, r7
    mov     r3, r8
    cmp     r5, #0
    bne     orig_read0
orig_read:
    push    {{r4, r5, r6, lr}}
    mov     r5, r1
    b.w     {READ + 4:#x}
orig_read0:
    push    {{r4, r5, r6, lr}}
    movs    r5, #0
    b.w     {READ0 + 4:#x}

cache_write:
    push    {{r0, r1, r2, r3, r4, lr}}
    mov     r4, r0
    bl      inval
    pop.w   {{r0, r1, r2, r3, r4, lr}}
    push    {{r4, r5, r6, lr}}
    mov     r5, r1
    b.w     {WRITE + 4:#x}
cache_write0:
    push    {{r0, r1, r2, r3, r4, lr}}
    movs    r4, #0
    bl      inval
    pop.w   {{r0, r1, r2, r3, r4, lr}}
    push    {{r4, r5, r6, lr}}
    movs    r5, #0
    b.w     {WRITE0 + 4:#x}
inval:
    {mw('r0', ST)}
    ldr     ip, [r0]
    cmp.w   ip, #1
    bne     iv_done
    adds    r0, #0x10
    movs    r3, #{NENT}
iv_lp:
    ldr     ip, [r0, #8]
    cmp     ip, r4
    bne     iv_nx
    ldr     ip, [r0]
    sub.w   ip, ip, r1
    cmp     ip, r2
    itt     lo
    movlo.w ip, #0
    strlo.w ip, [r0, #4]
iv_nx:
    adds    r0, #12
    subs    r3, #1
    bne     iv_lp
iv_done:
    bx      lr

cache_begin:
    {mw('r1', ST)}
    movs    r2, #1
    str     r2, [r1]
    movs    r2, #0
    str     r2, [r1, #8]
    movs    r3, #{NENT}
bg_lp:
    str     r2, [r1, #0x14]
    adds    r1, #12
    subs    r3, #1
    bne     bg_lp
    b.w     {PROGRESS:#x}
cache_end:
    {mw('r1', ST)}
    movs    r2, #0
    str     r2, [r1]
    b.w     {PROGRESS:#x}
"""

# regenerated with --print-bytes
PREBUILT = {k: bytes.fromhex(v) for k, v in {
    'cache': '00f00ab800f00db800f084b800f08cb800f0b1b800f0beb82de9f0470446002503e02de9f0470024012506460f469846012a5ed14df20020c0f209300168012956d144f68421c0f2003109780d294fd11030002100224ff0ff33d0f804c0bcf1000f07d0d0f800e0be4503d1d0f808e0a64527d09c4501d263460a460c3001311229ead39146012200f037f8c0b94df20030c0f2093000eb492041464ff4007206f073f84df20020c0f209308168013181600c2209fb02031f6159619c610020bde8f0874df20022c0f2093293680133936043604df20030c0f2093000eb412140464ff4007206f050f80020bde8f087012200f002f8bde8f087304639464346002d03d170b50d460ff061bc70b500250ff007bd1fb5044600f010f8bde81f4070b50d4611f06cbb1fb5002400f006f8bde81f4070b5002511f08abb4df20020c0f20930d0f800c0bcf1010f12d110301223d0f808c0a44509d1d0f800c0aceb010c94453cbf4ff0000cc0f804c00c30013beed170474df20021c0f2093101220a6000228a6012234a610c31013bfbd128f0aebe4df20021c0f2093100220a6028f0a6be',
}.items()}


def code():
    b = keystone_asm(ASM, CAVE)
    if b is None:
        b = PREBUILT['cache']
    elif 'cache' in PREBUILT and PREBUILT['cache'] != b:
        raise SystemExit('turbo300: keystone output differs from PREBUILT (run --print-bytes)')
    assert CAVE + len(b) <= CAVE_END, hex(CAVE + len(b))
    return b


def addr(name):
    return CAVE + 4 * ENTRIES.index(name)


def sites():
    b = code()
    bw = _bw
    return [
        (0, CAVE - 2, H(CAVE_STOCK), None),                                   # cave still stock
        (0, CAVE, None, b),
        (0, READ, H('70b5 0d46'), bw(READ, addr('cache_read'))),
        (0, READ0, H('70b5 0025'), bw(READ0, addr('cache_read0'))),
        (0, WRITE, H('70b5 0d46'), bw(WRITE, addr('cache_write'))),
        (0, WRITE0, H('70b5 0025'), bw(WRITE0, addr('cache_write0'))),
        (5, BEGIN_AT, H('fff7c5ff'), thumb_bl(BEGIN_AT, addr('cache_begin'))),  # progress(0)
        (5, END_AT, H('fff788ff'), thumb_bl(END_AT, addr('cache_end'))),        # progress(3)
        (0, LOGO_AT, H('1920 1af0'), H('0a20')),                              # boot logo: 25 -> 10 ms
    ]


def _bw(src, dst):
    """Thumb-2 b.w"""
    bl = bytearray(thumb_bl(src, dst))
    bl[3] &= ~0x40 & 0xff                     # bl (11x1) -> b.w (10x1): clear bit 14 of the 2nd halfword
    return bytes(bl)


def apply(raw):
    raw = bytearray(raw[:parse_header(bytes(raw))['size']])
    apply_sites(raw, sites())
    return fwtool.finalize(bytes(raw))


if __name__ == '__main__':
    if sys.argv[1:] == ['--print-bytes']:
        print(f"    'cache': '{keystone_asm(ASM, CAVE).hex()}',")
        raise SystemExit
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    out = apply(open(sys.argv[1], 'rb').read())
    open(sys.argv[2], 'wb').write(out)
    print(f"wrote {sys.argv[2]}  (turbo300: refresh sector cache, faster boot logo; {len(code())} bytes "
          f"at {CAVE:#x})")
