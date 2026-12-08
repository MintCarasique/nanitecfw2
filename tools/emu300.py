#!/usr/bin/env python3
"""Emulator checks for V3.0.0 builds (mods/nanitec300.py).

  python3 tools/emu300.py IMG WORKDIR ramwatch       stock image: who writes the RAM the mod uses
  python3 tools/emu300.py IMG WORKDIR shuffle        Shuffle / Random Album from the main menu
  python3 tools/emu300.py IMG WORKDIR history        next/prev walk the shuffle history (60 s tracks)
  python3 tools/emu300.py IMG WORKDIR power off       clocks, sleeping and wheel timer while playing (default settings; Power saving On: tools/settingstest300.py)
  python3 tools/emu300.py IMG WORKDIR titles         library uses TITLE tags (needs ffmpeg for test files)
  python3 tools/emu300.py IMG WORKDIR turbo REF.IMG  device reads during a library update, IMG vs REF.IMG
                                                     (same image without turbo300); databases must match
  python3 tools/emu300.py IMG WORKDIR opus           .opus files scanned with their tags and played (ffmpeg)

WORKDIR gets the virtual eMMC, generated music and screenshots.
"""
import math, os, shutil, struct, sys, wave

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from emu.board import EchoNano      # noqa: E402
import mkdisk                       # noqa: E402
from echonano import first_boot     # noqa: E402
from unicorn import UC_HOOK_MEM_WRITE, UC_HOOK_CODE   # noqa: E402

SCREEN = 0x03004A84                 # current screen (V3.0.0; V2.0.0 0x03004A74), 0x0d = library update
SETTINGS = 0x0300C190
WATCH = (0x0309D168, 0x0309FFF0)    # above seg40's end, below NanoCRebootFlag


def tone(path, seconds, hz):
    with wave.open(path, 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(44100)
        fr = bytearray()
        for i in range(int(44100 * seconds)):
            v = int(6000 * math.sin(2 * math.pi * hz * i / 44100))
            fr += struct.pack('<hh', v, v)
        w.writeframes(bytes(fr))


def make_music(d):
    orig_make_music(d)


def orig_make_music(d):
    hz = 200
    for a in range(4):
        for t in range(1, 6):
            p = os.path.join(d, f'Artist{a}', f'Album{a}')
            os.makedirs(p, exist_ok=True)
            tone(os.path.join(p, f'{t:02d} Song{a}{t}.wav'), 1.5, hz)
            hz += 37


class Run:
    def __init__(self, img, nand, shots, tag):
        self.b = EchoNano(img, disk=nand)
        self.b.uart.out = open(os.path.join(shots, f'{tag}_uart.log'), 'w', encoding='utf-8', errors='replace')
        self.uc = self.b.m.uc
        self.shots, self.tag, self.n = shots, tag, 0
        self.adv(7)

    def adv(self, t):
        end = self.b.vtime() + t
        while self.b.vtime() < end:
            if not self.b.step():
                raise SystemExit(f'{self.tag}: emulation stopped at {self.b.vtime():.2f} s')

    def shot(self, name):
        self.n += 1
        p = os.path.join(self.shots, f'{self.tag}_{self.n:02d}_{name}.png')
        self.b.screenshot(p, scale=3)
        return p

    def press(self, *keys, after=0.7, hold=0.12):
        for k in keys:
            self.b.key(k, True); self.adv(hold); self.b.key(k, False); self.adv(after)

    def update_library(self):
        self.press('prev', 'ok', 'prev', 'ok', after=0.6)   # Media library > Update media library
        t0 = self.b.vtime()
        while bytes(self.uc.mem_read(SCREEN, 1)) == b'\x0d' or self.b.vtime() < t0 + 8:
            self.adv(2)
        self.adv(3)

    def close(self):
        self.b.emmc.disk.flush(); self.b.emmc.disk.f.close()


def setup(img, work):
    os.makedirs(work, exist_ok=True)
    music, nand = os.path.join(work, 'music'), os.path.join(work, 'nand.img')
    if not os.path.exists(music):
        make_music(music)
    if os.path.exists(nand):
        os.remove(nand)
    mkdisk.build(img, nand)
    first_boot(img, nand)
    mkdisk.copy_tree(nand, music, offset=mkdisk.user_partition_offset(nand))
    return nand


def ramwatch(img, work):
    nand = setup(img, work)
    r = Run(img, nand, work, 'ram')
    writes = {}
    def hook(uc, access, addr, size, value, _):
        pc = uc.reg_read(__import__('unicorn').arm_const.UC_ARM_REG_PC)
        writes.setdefault(addr & ~0xff, set()).add(pc)
    r.uc.hook_add(UC_HOOK_MEM_WRITE, hook, begin=WATCH[0], end=WATCH[1])
    if r.b.coreb:
        r.b.coreb.m.uc.hook_add(UC_HOOK_MEM_WRITE, hook, begin=WATCH[0], end=WATCH[1])
    r.update_library()
    r.shot('after_update')
    r.press('ok', 'ok')            # Music play > first song
    r.adv(5)
    r.shot('playing')
    r.press('back', 'back', 'prev', 'ok', after=1)   # browse the library a bit
    r.press('next', 'next', 'ok', after=1)
    r.shot('browse')
    r.close()
    print(f'writes in {WATCH[0]:#x}..{WATCH[1]:#x}:')
    for blk in sorted(writes):
        print(f'  {blk:#x}: pcs {sorted(hex(p) for p in writes[blk])[:6]}')
    if not writes:
        print('  none')


MUSIC_TYPE = 0x0300C4AE
BROWSER_TITLE = 0x0300E7F4
LIST_CURSOR = 0x0300EA58
CLOCK_SUMS, LOOP, SLEEP = 0x0306B710, 0x03064FD2, 0x03064FD6
TIMER_SETUP = 0x0305428E
failures = []


def check(ok, what):
    print(('  ok    ' if ok else '  FAIL  ') + what)
    if not ok:
        failures.append(what)


def u8(r, a):
    return r.uc.mem_read(a, 1)[0]


def u16(r, a):
    return struct.unpack('<H', bytes(r.uc.mem_read(a, 2)))[0]


MENU_CURSOR = 0x0300E6F0


def pix(r):
    return bytes(v for row in r.b.oled.pixels() for v in row)


def wait_for(r, cond, limit=8.0, step=0.25):
    t0 = r.b.vtime()
    while not cond() and r.b.vtime() < t0 + limit:
        r.adv(step)
    return cond()


def go_home(r, home):
    for _ in range(8):
        if u8(r, SCREEN) == home:
            return True
        r.press('back', after=0.8)
    return u8(r, SCREEN) == home


def menu_to(r, idx):
    for _ in range(10):
        if u16(r, MENU_CURSOR) == idx:
            return True
        r.press('next', after=0.4)
    return False


def shuffle(img, work):
    nand = setup(img, work)
    r = Run(img, nand, work, 'shuf')
    home = u8(r, SCREEN)
    print(f'        main menu screen id {home:#x}, cursor {u16(r, MENU_CURSOR)}')
    r.update_library()
    songs = u16(r, SETTINGS + 0x30)
    check(songs == 20, f'All Songs count at settings+0x30: {songs} (expected 20)')
    check(go_home(r, home), 'back to the main menu')
    # wrap both ways
    start = u16(r, MENU_CURSOR)
    r.press('next', after=0.4)
    for _ in range(8):
        if u16(r, MENU_CURSOR) == 0:
            break
        r.press('next', after=0.4)
    r.press('prev', after=0.5)
    check(u16(r, MENU_CURSOR) == 6, f'prev from item 0 -> {u16(r, MENU_CURSOR)} (expected 6)')
    r.shot('menu_item6')
    r.press('next', after=0.5)
    check(u16(r, MENU_CURSOR) == 0, f'next from item 6 -> {u16(r, MENU_CURSOR)} (expected 0)')
    plays = []
    for rnd in range(4):
        check(menu_to(r, 5), f'round {rnd}: cursor on Shuffle')
        r.shot(f'menu_shuffle{rnd}')
        menu_pix = pix(r)
        r.press('ok', after=0.3)
        playing = wait_for(r, lambda: pix(r) != menu_pix and pix(r)[:4096] != menu_pix[:4096], limit=12)
        r.adv(4)
        r.shot(f'shuffle_play{rnd}')
        mode, order = u8(r, SETTINGS + 0x6d), u8(r, SETTINGS + 0x6f)
        check(playing and mode & 3 == 3 and order == 1,
              f'round {rnd}: Now Playing {playing}, play mode {mode:#x} order {order} (shuffle)')
        plays.append(pix(r))
        r.press('back', after=1.2)
        title = u16(r, BROWSER_TITLE)
        r.shot(f'shuffle_back{rnd}')
        check(title == 0x5a, f'round {rnd}: Back lands in a list titled {title:#x} (expected 0x5a All Songs)')
        check(go_home(r, home), f'round {rnd}: home')
    distinct = len(set(p[:128 * 16] for p in plays))     # top half: the song title line
    check(distinct > 1, f'{distinct} different songs in {len(plays)} shuffle starts')
    # Random Album: 7th item
    check(menu_to(r, 6), 'cursor on Random Album')
    r.shot('menu_album')
    menu_pix = pix(r)
    r.press('ok', after=0.3)
    playing = wait_for(r, lambda: pix(r) != menu_pix, limit=12)
    r.adv(4)
    r.shot('album_play')
    mode, order = u8(r, SETTINGS + 0x6d), u8(r, SETTINGS + 0x6f)
    check(playing and order == 0 and mode & 3 != 3,
          f'random album: Now Playing {playing}, play mode {mode:#x} order {order} (in order)')
    r.press('back', after=1.2)
    r.shot('album_back')
    print(f'        after Back: title {u16(r, BROWSER_TITLE):#x}, level {u16(r, LIST_CURSOR + 0xa)}, '
          f'index {u16(r, LIST_CURSOR + 0xc)}')
    check(go_home(r, home), 'home')
    r.close()



def long_music(d):
    """12 one-minute tones in 3 albums: long enough that nothing ends while we press keys"""
    for i in range(12):
        p = os.path.join(d, f'Artist{i % 3}', f'Album{i % 3}')
        os.makedirs(p, exist_ok=True)
        hz = 200 + 40 * i
        sec = bytearray()
        for k in range(44100):
            v = int(5000 * math.sin(2 * math.pi * hz * k / 44100))
            sec += struct.pack('<hh', v, v)
        with wave.open(os.path.join(p, f'{i:02d} Track{i:02d}.wav'), 'wb') as w:
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(44100)
            w.writeframes(bytes(sec) * 60)


def history(img, work):
    global make_music
    make_music = long_music
    nand = setup(img, work)
    r = Run(img, nand, work, 'hist')
    r.update_library()
    go_home(r, 0)
    ids = {}

    def title():                        # the song-title line of Now Playing
        return ids.setdefault(pix(r)[:128 * 12], len(ids))

    def walk(seq, label):
        hist, idx, ok, out = [title()], 0, True, []
        for k in seq:
            r.press(k, after=3)
            t = title()
            if k == 'next' and idx == len(hist) - 1:
                good = t not in hist    # end of the history: a track not played yet
                hist.append(t)
                idx += 1
            else:
                idx = idx + 1 if k == 'next' else max(0, idx - 1)
                good = t == hist[idx]
            ok &= good
            out.append(f'{k}:{t}' + ('' if good else '!'))
        print(f'        {label}: start:{hist[0]} ' + ' '.join(out))
        check(ok, f'{label}: every next/prev follows the shuffle history')

    menu_to(r, 5)
    r.press('ok', after=7)
    walk(['next', 'next', 'next', 'prev', 'next', 'next', 'prev', 'prev', 'prev',
          'next', 'next', 'next', 'next'], 'shuffle')
    seen = []
    for _ in range(12):
        r.press('next', after=2.5)
        seen.append(title())
    check(len(set(seen[-6:])) > 1, f'playback goes on past the end of the permutation: {seen}')
    go_home(r, 0)
    menu_to(r, 6)
    r.press('ok', after=7)
    a = title(); r.press('next', after=3); b = title(); r.press('prev', after=3); c = title()
    r.press('next', after=3); d = title()
    check(a != b and c == a and d == b, f'in-order album: next/prev stay sequential ({a} {b} {c} {d})')
    r.close()


def power(img, work):
    nand = setup(img, work)
    r = Run(img, nand, work, 'pwr')
    r.update_library()
    r.press('back', 'back', 'back', after=0.6)
    sums, periods, cnt = [], [], {'loop': 0, 'sleep': 0}
    from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_R2
    def hook(uc, addr, size, _):
        if addr == CLOCK_SUMS:
            sums.append(struct.unpack('<6I', bytes(uc.mem_read(uc.reg_read(UC_ARM_REG_SP) + 4, 24))))
        elif addr == LOOP:
            cnt['loop'] += 1
        elif addr == SLEEP:
            cnt['sleep'] += 1
        else:
            periods.append(uc.reg_read(UC_ARM_REG_R2))
    for a in (CLOCK_SUMS, LOOP, SLEEP, TIMER_SETUP):
        r.uc.hook_add(UC_HOOK_CODE, hook, begin=a, end=a)
    r.press('ok', 'ok')                 # Music play > first song
    r.adv(6)
    r.shot('playing')
    # steady state while playing: the last sum (a short boost phase, row 35, runs when a track opens)
    b_core = sums[-1][4] // 1_000_000 if sums else 0
    print(f'        B-core sums seen: {sorted(set(v[4] // 1_000_000 for v in sums))} MHz')
    print(f'        decode core {b_core} MHz, main loop {cnt["loop"]} passes / {cnt["sleep"]} sleeps, '
          f'wheel timer {sorted(set(periods)) or "not re-armed"} us')
    r.close()
    return b_core, cnt, periods


TAGGED = [   # (folder, file, ffmpeg format args, TITLE tag or None)
    ('Tags', '01 file_one.mp3', ['-c:a', 'libmp3lame', '-b:a', '64k'], 'Morning Light'),
    ('Tags', '02 file_two.mp3', ['-c:a', 'libmp3lame', '-b:a', '64k'], 'Ночной город'),
    ('Tags', '03 file_three.flac', ['-c:a', 'flac'], 'Zebra Crossing'),
    ('Tags', '04 untagged.mp3', ['-c:a', 'libmp3lame', '-b:a', '64k'], None),
]


def tagged_music(d):
    import subprocess
    if not shutil.which('ffmpeg'):
        raise SystemExit('titles test needs ffmpeg on PATH')
    for i, (folder, name, fmt, title) in enumerate(TAGGED):
        os.makedirs(os.path.join(d, folder), exist_ok=True)
        meta = ['-metadata', f'title={title}', '-metadata', 'artist=Tester',
                '-metadata', 'album=Tag Test', '-metadata', f'track={i + 1}'] if title else                ['-map_metadata', '-1', '-id3v2_version', '0', '-write_id3v1', '0']
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i',
                        f'sine=frequency={300 + 50 * i}:duration=30:sample_rate=44100',
                        '-ac', '2', *fmt, *meta, os.path.join(d, folder, name)], check=True)


def titles(img, work):
    global make_music
    make_music = tagged_music
    nand = setup(img, work)
    r = Run(img, nand, work, 'titles')
    home = u8(r, SCREEN)
    r.update_library()
    r.close()
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import dbcheck
    d = dbcheck.Dump.from_nand(nand)
    count = struct.unpack_from('<H', d.read(0, 0x40), 0x2e)[0]
    got = {x['file']: x['title'] for x in dbcheck.records(d, count) if x['file']}
    for folder, name, _, title in TAGGED:
        want = title or name
        have = next((t for f, t in got.items() if f == name or f.startswith(name.rsplit('.', 1)[0])), None)
        print(f'        {name:20s} -> {have!r}')
        check(have is not None and (have == want or (title is None and name.startswith(have))),
              f'{name}: title {have!r} (expected {want!r})')
    r = Run(img, nand, work, 'titles2')
    if go_home(r, home) and menu_to(r, 5):       # Shuffle, then Back lands in All Songs
        menu_pix = pix(r)
        r.press('ok', after=0.3)
        wait_for(r, lambda: pix(r) != menu_pix, limit=12)
        r.adv(3)
        r.press('back', after=1.2)
        r.shot('all_songs')
    r.close()


READ_BODY = (0x03061246, 0x0306139A)   # card_read / slot-0 read wrapper, after the first 4 bytes:
                                       # reached once per real device read, with or without turbo300


def turbo_music(d):
    orig_make_music(d)
    tagged_music(d)


def library_reads(img, work, tag):
    global make_music
    make_music = turbo_music
    nand = setup(img, work)
    r = Run(img, nand, work, tag)
    cnt = {a: 0 for a in READ_BODY}
    def hook(uc, addr, size, _):
        if uc.mem_read(SCREEN, 1)[0] == 0x0d:
            cnt[addr] += 1
    for a in READ_BODY:
        r.uc.hook_add(UC_HOOK_CODE, hook, begin=a, end=a)
    t0 = r.b.vtime()
    r.update_library()
    t = r.b.vtime() - t0
    r.close()
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import dbcheck
    d = dbcheck.Dump.from_nand(nand)
    count = struct.unpack_from('<H', d.read(0, 0x40), 0x2e)[0]
    recs = [tuple(sorted(x.items())) for x in dbcheck.records(d, count)]
    print(f'        {tag}: internal flash {cnt[READ_BODY[0]]}, SD {cnt[READ_BODY[1]]} reads, {count} songs, '
          f'{t:.1f} s emulated')
    return cnt, recs


def turbo(img, work):
    if len(sys.argv) < 5:
        raise SystemExit('turbo needs REF.IMG (the same build without turbo300)')
    ref = sys.argv[4]
    c0, r0 = library_reads(ref, os.path.join(work, 'ref'), 'ref')
    c1, r1 = library_reads(img, os.path.join(work, 'mod'), 'turbo')
    a0, a1 = sum(c0.values()), sum(c1.values())
    print(f'        all device reads {a0} -> {a1} ({100 * (a1 - a0) / max(a0, 1):+.0f} %)')
    check(r0 == r1 and len(r1) > 0, f'same database ({len(r1)} songs)')
    check(a1 < a0 * 0.7, 'at least 30 % fewer device reads')


OPUS_FILES = [('Opus', '01 low.opus', 440, 'Low Tone'), ('Opus', '02 high.opus', 660, 'High Tone')]


def opus_music(d):
    import subprocess
    if not shutil.which('ffmpeg'):
        raise SystemExit('opus test needs ffmpeg on PATH')
    for i, (folder, name, hz, title) in enumerate(OPUS_FILES):
        os.makedirs(os.path.join(d, folder), exist_ok=True)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i',
                        f'sine=frequency={hz}:duration=40:sample_rate=48000', '-ac', '2',
                        '-c:a', 'libopus', '-b:a', '128k',
                        '-metadata', f'title={title}', '-metadata', 'artist=Opus Tester',
                        '-metadata', 'album=Opus Test', '-metadata', f'track={i + 1}',
                        os.path.join(d, folder, name)], check=True)


def opus(img, work):
    global make_music
    make_music = opus_music
    nand = setup(img, work)
    r = Run(img, nand, work, 'opus')
    r.update_library()
    r.shot('after_update')
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import dbcheck
    d = dbcheck.Dump.from_nand(nand)
    count = struct.unpack_from('<H', d.read(0, 0x40), 0x2e)[0]
    recs = list(dbcheck.records(d, count))
    titles = {x['title'] for x in recs}
    print(f'        {count} songs: {sorted(titles)}')
    check(count == len(OPUS_FILES) and titles == {t for *_, t in OPUS_FILES}, '.opus scanned with TITLE tags')
    import wave
    path = os.path.join(work, 'opus_play.wav')
    r.press('back', 'back', 'back', after=0.6)
    w = r.b.capture_audio(path)
    r.press('ok', 'ok')                 # Music play > first song
    r.adv(6)
    r.shot('playing')
    w.close()
    r.b.audio_out = None
    r.close()
    with wave.open(path) as w:
        pcm = w.readframes(w.getnframes())
    left = struct.unpack(f'<{len(pcm) // 2}h', pcm)[0::2]
    tail = left[len(left) // 3:]                    # skip the start of playback
    peak = max((abs(v) for v in tail), default=0)
    zc = sum(1 for a, b in zip(tail, tail[1:]) if (a < 0) != (b < 0))
    cyc = zc / 2 / max(len(tail), 1)                # cycles per output sample
    hz = cyc * 48000
    print(f'        captured {len(left)} frames, peak {peak}, tone {hz:.0f} Hz (at 48 kHz)')
    check(peak > 2000 and any(abs(hz - f) < 0.03 * f for _, _, f, _ in OPUS_FILES), 'plays the Opus tone')


def main(argv):
    if len(argv) < 3:
        raise SystemExit(__doc__)
    img, work, what = argv[0], argv[1], argv[2]
    res = {'ramwatch': ramwatch, 'shuffle': shuffle, 'history': history, 'power': power, 'titles': titles,
           'turbo': turbo, 'opus': opus}[what](img, work)
    if what == 'power' and len(argv) > 3:
        b_core, cnt, periods = res
        if argv[3] == 'on':
            check(0 < b_core <= 288 and cnt['sleep'] == cnt['loop'] > 0 and set(periods) <= {1000},
                  'lower clocks, sleeps on every pass, 1000 us wheel')
        else:
            check(b_core > 288 and cnt['sleep'] < cnt['loop'] and set(periods) <= {400},
                  'stock clocks, 400 us wheel')
    if what != 'ramwatch':
        print('\nall checks passed' if not failures else f'\n{len(failures)} check(s) failed')
        sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main(sys.argv[1:])
