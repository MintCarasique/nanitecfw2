# nanitecfw2

Custom firmware mods for the **SNOWSKY (FiiO) ECHO NANO**, firmware **V2.0.0** (`NANOV200.IMG`)
and **V3.0.0** (`NANOV300.IMG`), and the emulator they were built and tested in.

> **This fork** adds the [V3.0.0 port](#v300-nanitec300) of all four mods (nanitec, navilib, turbo,
> opus): Shuffle and Random Album in the main menu with a proper shuffle icon, **true shuffle**
> (next/prev walk a hidden shuffled playlist, like an iPod), titles from tags, albums by ALBUM +
> ALBUMARTIST, CUE sheets and Power saving switches in Settings, a faster library refresh, Opus
> playback and the nanitec fixes. Everything below that section is the
> upstream V2.0.0 documentation.

## V3.0.0: nanitec300, turbo300, opus300

![V3.0.0 main menu](docs/v300_menu.png)

| Feature | |
|---|---|
| **Shuffle** (main menu, 6th item, crossed-arrows icon) | Shuffle play mode, starts a random song from All Songs. Back lands on All Songs |
| **True shuffle** | V3.0.0 already keeps a hidden shuffled playlist with a cursor, but a leftover shortcut made *prev, next* play a new random track instead of the one you came back from. Now next/prev always walk the history: *next, next, prev, next* replays the same tracks, and no track repeats until all have played |
| **Random Album** (7th item) | A random album, in order from track 1 |
| Hold-to-scroll acceleration | Holding next/prev in library lists speeds up after 1, 3 and 6 s |
| Skip unsupported tracks | No popup; playback stops after 10 failures in a row |
| Screen-off key crash fix | Keys with the screen off go to the music service only while it is loaded |
| **Titles from tags** | Library lists show the TITLE tag (MP3, FLAC, Ogg, ...) instead of the file name; files without one keep the file name |
| **Navidrome-style albums** | Albums are keyed by ALBUM + ALBUMARTIST (else ARTIST), so two "Remixes" by different artists stay two albums; `ALBUM ARTIST` / `ALBUM_ARTIST` accepted; the first ARTIST / ALBUMARTIST wins; `A; B` is listed under A |
| **Library compare fix** | Stock V3.0.0 compares only the first 4 characters when it sorts and groups the library, so "Artist A" and "Artist B" become one artist. The full compare from V2.0.0 is back |
| **CUE sheets** (Music Settings) | Off (default): `.cue` files are ignored, every audio file is one song. Stock: the stock behaviour |
| **Power saving** (System Settings) | Off (default) / On: decode core 144 MHz for MP3/AAC/WMA/WAV, 240 for OGG, 288 for FLAC/ALAC (stock up to 480); the CPU sleeps between events with the screen on; wheel polled every 1 ms instead of 0.4 ms |
| **Faster library refresh** (turbo300) | A sector cache in free RAM while *Update media library* runs: −36 % device reads in the emulator test, identical database. (V2.0.0's turbo has a 28-sector cache; V3.0.0 has room for 18, see [docs](docs/V300.md#turbo-and-opus-on-v300)) |
| Faster boot logo (turbo300) | 10 ms per frame instead of 25 |
| **Opus playback** (opus300) | `.opus` files are browsed, scanned with their tags and played (CELT, as libopus/ffmpeg make music files); Music support lists `OPUS:16bit/48kHz`. Same decoder and limits as [V2.0.0's opus](mods/README.md#opus-opus-playback) |
| About | `3.0.0m` |

**Build** (Python 3, standard library only; `capstone` optional for the cave check):

```sh
./build300.sh NANOV300.IMG            # out/NANOV300_mod.IMG
# or step by step:
python3 mods/nanitec300.py NANOV300.IMG nanitec.IMG
python3 mods/turbo300.py nanitec.IMG turbo.IMG
python3 mods/opus300.py turbo.IMG out/NANOV300_mod.IMG
```

The script accepts only the official V3.0.0 image (SHA‑256
`5970e2653fc098c6e85601f1a5701140fe9c23c2e58a2d022af749c86e342780`), checks the stock bytes at every
patch site and fixes up the header copy and CRC. The image is dated 2026‑11‑30, the same day as stock.

**Install:** rename the image to `NANOV300.IMG`, copy it to the root of the internal storage (not the
microSD card), eject, power off, power on, then run *Media Library → Update media library* once (titles
and album keys are made by the scanner). **Back to stock:** install the official `NANOV300.IMG` the
same way (the updater doesn't compare dates). If the player doesn't boot, you need Loader mode, see
[Recovery](#recovery).

How the port was done, what changed in V3.0.0, the true-shuffle analysis and the test results:
[docs/V300.md](docs/V300.md). Emulator tests: `python3 tools/emu300.py IMG WORKDIR shuffle|history|titles|opus`,
`… turbo REF.IMG`
and `python3 tools/settingstest300.py IMG` (library rules, CUE sheets, Power saving, settings saved
across a reboot).

Tested in the emulator, plus an earlier build of the port on a real player. Use at your own risk.

---

# V2.0.0 (upstream)

It started as a port of [nanitecfw](https://github.com/maaraneasi/nanitecfw), which patches V1.7.0,
to V2.0.0. It then grew a Navidrome-style library, a faster library refresh and Opus playback.

> Not affiliated with FiiO or SNOWSKY. This repo holds only patch scripts, sources and tools, not
> firmware. You build the image yourself from the official file. Code mods can brick a player: read
> [Recovery](#recovery) before flashing. Use at your own risk.

> **If you flashed a build from before 2026‑11‑26:** it has a bug that crashes any file
> create/rename/delete on the player. Updating from it loops (see [Recovery](#recovery)); install
> the current build as described in [Upgrading from an older build](#upgrading-from-an-older-build).

![emulator](docs/window.png)

## Features

| Feature | Mod | Details |
|---|---|---|
| **Navidrome-style library**: albums grouped by ALBUM + ALBUMARTIST, titles from tags, `ALBUM ARTIST` / `ALBUM_ARTIST` read, `A; B` artists listed under A, first value wins for repeated tags, `.cue` sheets ignored (a stock bug made them shift every album after them onto the wrong songs; Settings switch back to Stock) | navilib | [docs](mods/README.md#navilib-navidrome-style-library-for-the-echo-nano-v200) |
| **Skip unsupported tracks** silently instead of a popup | nanitec | [docs](mods/README.md#nanitec-fixes-ported-from-nanitecfw) |
| **Fixes a stock crash after a library refresh**: holding next/prev once the screen had timed out jumped into unloaded code and rebooted the player | nanitec | |
| **Shuffle** and **Random Album** main-menu items | nanitec | |
| **Hold-to-scroll acceleration** in library lists | nanitec | |
| **Power saving** switch in System Settings (lower decode clocks, CPU sleeps between events, slower wheel polling); used to be the separate `--power` image | navilib | [docs](mods/README.md#settings) |
| About shows `2.0.0m` | nanitec | |
| **Faster library refresh** (sector cache: −81% device reads) and faster boot logo | turbo | [docs](mods/README.md#turbo-faster-library-refresh-and-boot) |
| **Opus playback**: `.opus` browsed, scanned, tagged and played on FAT32 and exFAT cards (fixed-point libopus CELT decoder in the Ogg codec image); listed under Settings → Music support | opus | [docs](mods/README.md#opus-opus-playback) |
| **Faster Ogg/Opus tag scan**: the stock comment parser no longer re-reads tag padding up to 512 times per file | opus | |
| Recovery image (stock code, newer date) | nanitec `--recovery` | |

| ![albums](docs/navilib_albums.png) | ![opus in the browser](docs/opus_browser.png) | ![opus now playing](docs/opus_now_playing.png) |
|---|---|---|

Everything was tested in the emulator: UI, library scans, updates, and the audio captured from the
emulated I²S compared against reference decodes. Every build is checked by `tools/cavecheck.py`:
no byte the mods overwrite may be referenced by live stock code.

## Requirements

- FiiO's official **V2.0.0** `NANOV200.IMG` (2026‑10‑29), SHA‑256
  `e60ddde7ceae9c83f95db7710f4633a31cf72295d4821128274718dec16ff993`.
- Python 3 (developed with 3.13). Building the images needs only the standard library. The emulator and tools need
  `pip install -r requirements.txt`.
- Only for rebuilding the bundled machine code (`--rebuild`): `clang` and `ld.lld` (thumbv7m), the
  libopus source (see `mods/opus/build.sh`) and `keystone-engine`. Prebuilt bytes are included, so
  you don't need any of this to build the images.

## Build

**In the browser:** [rcdri.github.io/nanitecfw2](https://rcdri.github.io/nanitecfw2/). Choose the
official `NANOV200.IMG` and it gives you the modded image and the recovery image. It runs this
repo's scripts with [Pyodide](https://pyodide.org/) (`web/build.py`, the same bytes as `build.sh`),
in the tab: the firmware isn't uploaded anywhere.

**On your computer:**

```sh
./build.sh NANOV200.IMG            # writes out/
```

| Output | Contents | Date |
|---|---|---|
| `out/NANOV200_mod.IMG` | navilib + nanitec + turbo + opus | 2026‑10‑31 |
| `out/NANOV200_recovery.IMG` | unmodified V2.0.0 code | 2026‑10‑31 |

Each mod also runs on its own, on stock or on another mod's output (`python3 mods/<mod>.py IN.IMG
OUT.IMG`). Every script checks the original bytes at each patch site and refuses an image it doesn't
recognize. When `capstone` is installed, `build.sh` also runs `tools/cavecheck.py` on the results
and fails if any overwritten byte is still used by the firmware.

## Install

1. Rename the image to `NANOV200.IMG` and copy it to the **root of the player's internal storage**,
   not the microSD card and not a folder. Case doesn't matter. At boot V2.0.0 looks for
   `NANOV100.IMG` … `NANOV399.IMG` (or `NANOV001.IMG`) in that root, and nowhere else.
2. Eject, unplug, then power off fully (hold power) and power on. The check runs while it boots.
   The player shows 系统升级中 / 请勿关机! ("system upgrading, don't power off") while it writes both
   firmware copies, **deletes the file**, and restarts.
3. Check that it took: About shows `2.0.0m`, and the main menu has Shuffle and Random Album.
4. Run **Media library → Update media library** once. navilib changes the database layout, and
   `.opus` files need scanning.

The updater only checks the `RKnanoFW` tag and that the header copy matches. It writes the second
firmware copy, copies it over the first, then deletes the file. If the file is still there after a
reboot and the player booted normally, it never found the file (wrong folder, or the SD card). If
About still says `2.0.0`, the update didn't take.

Dates don't matter. The boot scan and the updater install any `NANOVnnn.IMG`, and FiiO's boot
loader always starts a valid copy 1 without comparing dates (see
[FIRMWARE_NOTES](docs/FIRMWARE_NOTES.md)). A build dated 2026‑11‑01 was once reported not to
install, but replaying it on the real player's flash layout works, so that attempt failed for
another reason. So `build.sh` dates every image
**2026‑10‑31**. Observed on real players:
- 10‑30 installed over stock (10‑29);
- 10‑31 installed over 10‑30 and over another 10‑31.

10‑31 over stock follows the same later-day-same-month pattern. `DATE=… RDATE=… ./build.sh …`
changes the date, but untested dates are a risk.

### Upgrading from an older build

Builds made before 2026‑11‑26 overwrote a constant pool that the firmware's file-delete code uses,
so the old updater crashes right after it has written the new firmware, before it can delete the
file. Install the current build normally anyway. The player shows the update screen, restarts,
and runs the update a second time, now with the fixed code. That second run deletes the file, and
the player starts normally. If it keeps updating after that, use [Recovery](#recovery).

## Recovery

**Back to stock:** flash `out/NANOV200_recovery.IMG` the same way. It's FiiO's code, dated
2026‑10‑31.

**Stuck in an update loop or not booting:** the boot loader has a USB recovery mode that the
firmware can't break.
1. Connect the player to a computer or to a phone over USB-OTG, and hold **forward + back** (the
   two skip keys) until a Rockchip device appears: `lsusb` shows `2207:262d`. The screen stays
   off in this mode.
2. Run `tools/echofix.py`. It needs Python 3 and root, and nothing else: no libusb, no pip. It
   talks to the device straight through Linux usbfs. On a rooted Android phone in Termux:

   ```sh
   pkg install python
   su -c "$PREFIX/bin/python echofix.py info"     # read-only: both firmware copies + the storage root
   su -c "$PREFIX/bin/python echofix.py fix"      # renames NANOV*.IMG -> .BAK (one directory sector)
   su -c "$PREFIX/bin/python echofix.py fallback" # see below
   su -c "$PREFIX/bin/python echofix.py dumpdb"   # read-only: media library database -> echodb.gz
   su -c "$PREFIX/bin/python echofix.py reboot"
   ```

   On a Linux PC, use `sudo python3 tools/echofix.py …`.

   `fix` saves the sector it changes to `echofix-backup-*.bin` first, reads it back to check it,
   and refuses to write anything if firmware copy 1 looks damaged.

   `info` also shows where the boot loader's fallback lands. Players flashed at the factory keep a
   stale header from that first flash between the two copies. The loader stops at it, so it never
   falls back to the real second copy. `fallback` clears that one sector the same careful way. It
   only acts when both firmware copies are complete and the stale copy is broken.
3. If a firmware copy itself is damaged, rewrite copy 1 from a stock `NANOV200.IMG` with
   `rkdeveloptool`. Copy 1 is at LBA 0. Write the image's first 11 MiB (`0xB00000` bytes) there in
   16-sector chunks and read each one back, as in TheMVS's
   [Echo Mini recovery](https://github.com/TheMVS/snowsky-echo-mini-recovery). Never use
   `rkdeveloptool ef`.

For the internal storage layout (firmware copies, raw data area, user FAT), see
[docs/FIRMWARE_NOTES.md](docs/FIRMWARE_NOTES.md#internal-storage-updates-and-recovery).

## Known limits

- The library stops at **8,192 songs** (a V2.0.0 limit). Files beyond that, in FAT directory order,
  are skipped.
- **Opus**: only CELT mode, which is what encoders produce for music at about 64 kbit/s stereo and
  up. Speech/low-bitrate (SILK/hybrid) files are refused, and multichannel isn't supported. Tags
  stored after a large embedded cover aren't read (the same as stock Ogg Vorbis).
- Power saving (System Settings) runs, but its battery gain hasn't been measured on hardware, and
  it's untested with hi-res (24/192) files.
- nanitecfw's library-refresh C code (5× faster refresh, Recent Albums, `CFWLOG.TXT`) isn't ported
  yet. See the [ideas backlog](mods/README.md#ideas-backlog-not-built-yet).

## Emulator

```sh
pip install -r requirements.txt
python3 echonano.py run NANOV200.IMG --sd sd.img --sd-music ~/Music/some-folder
python3 echonano.py script out/NANOV200_mod.IMG examples/demo.txt --audio-out play.wav
```

It runs both cores: the main core and the HiFi core running the real codec image. It also covers
the OLED, keys, eMMC, microSD, mailbox and DMA → I²S, so you can boot any image, use it from the
keyboard and record what it shows and plays. See [docs/EMULATOR.md](docs/EMULATOR.md) and the
image unpack/pack workflow in `fwtool.py`.

## Repository layout

| Path | What |
|---|---|
| `build.sh` | builds the two images from the official file |
| `index.html`, `web/` | the web patcher (GitHub Pages): `web/build.py` builds both images in one process, `web/worker.js` runs it with Pyodide |
| `mods/` | `navilib.py`, `nanitec.py`, `turbo.py` (+ `turbo/cache.c`), `opus.py` (+ `opus/`: decoder glue, build, `bench.py`), [`README.md`](mods/README.md) with what each mod patches and how it was tested |
| `echonano.py`, `emu/` | the emulator |
| `fwtool.py`, `rkfw.py`, `rkcrc.py`, `fwmem.py`, `mkdisk.py` | image unpack/pack/patch/CRC, eMMC/SD image helpers |
| `tools/fwre.py` | disassembly / reference search for the firmware |
| `tools/cavecheck.py` | proves no live code references the bytes a build overwrites (run by `build.sh`) |
| `tools/echofix.py` | RockUSB Loader-mode rescue: inspect the firmware copies, rename a stuck update file, copy the media database (`dumpdb`) |
| `tools/dbcheck.py` | checks a media database (from `echofix.py dumpdb` or an emulator image): does every album open the songs it should |
| `tools/navicheck.py` | predicts the navilib Album list from a music folder's tags |
| `tools/settingstest.py` | emulator test of the CUE sheets and Power saving settings (menus, saving, clocks, sleeping, wheel, library refresh) |
| `docs/` | [emulator](docs/EMULATOR.md), [firmware notes](docs/FIRMWARE_NOTES.md) (memory map, caves, routines), screenshots |
| `examples/` | emulator script example |

## Credits

- [nanitecfw](https://github.com/maaraneasi/nanitecfw) by Marek Pleskac (MIT). The nanitec mod
  relocates its V1.7.0 patches to V2.0.0.
- [libopus](https://opus-codec.org/) (BSD). `mods/opus/build/opus.bin` contains its CELT decoder.
  See [THIRD_PARTY.md](THIRD_PARTY.md).
- The RKnanoFW container format follows Rockbox's `utils/rknanoutils`.
- RockUSB commands follow rockchip-linux's `rkdeveloptool`. The Loader-mode approach comes from
  TheMVS's Echo Mini recovery.
