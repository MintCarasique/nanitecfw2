#!/usr/bin/env python3
"""Map code/data addresses from one ECHO NANO firmware build to another.

  python reloc.py OLD.IMG NEW.IMG addr SEG ADDR [ADDR...]   instruction address in segment SEG
  python reloc.py OLD.IMG NEW.IMG value CONST [CONST...]    a constant the code loads (global, function)

`addr` finds the same instruction in NEW by comparing a window of normalised
instructions (absolute addresses and pc-relative offsets blanked out).
`value` finds every place OLD's code loads CONST (literal pool, movw/movt,
adr, bl/b), maps each one, reads what NEW loads there and votes.
Needs capstone.
"""
import struct, sys, re
from collections import Counter
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_MCLASS

BASE = 0x03050000
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS)
md.skipdata = True

ADDR_RE = re.compile(r'#0x[0-9a-f]{6,8}\b')
PC_RE = re.compile(r'\[pc, #-?0x[0-9a-f]+\]|\[pc\]')


class Img:
    def __init__(self, path):
        self.raw = open(path, 'rb').read()
        base, cnt = struct.unpack_from('<II', self.raw, 0x200)
        assert base == BASE
        self.segs = [dict(zip(('code_va', 'code_pa', 'code_sz', 'data_va', 'data_pa', 'data_sz', 'bss_pa', 'bss_sz'),
                              struct.unpack_from('<8I', self.raw, 0x208 + 32 * i))) for i in range(cnt)]
        self._dis = {}

    def code(self, k):
        s = self.segs[k]
        f = s['code_va'] - BASE + 0x200
        return s['code_pa'], self.raw[f:f + s['code_sz']]

    def file_off(self, k, addr, n=1):
        s = self.segs[k]
        for pa, va, sz in ((s['code_pa'], s['code_va'], s['code_sz']), (s['data_pa'], s['data_va'], s['data_sz'])):
            if pa <= addr and addr + n <= pa + sz:
                return va - BASE + 0x200 + addr - pa
        raise KeyError(f'seg{k} {addr:#x}')

    def word(self, k, addr):
        return struct.unpack_from('<I', self.raw, self.file_off(k, addr, 4))[0]

    def dis(self, k):
        """[(addr, size, text, normalised text, referenced value or None)]"""
        if k in self._dis:
            return self._dis[k]
        pa, c = self.code(k)
        out, movw = [], {}
        for ins in md.disasm(c, pa):
            txt = f'{ins.mnemonic} {ins.op_str}'
            val = None
            m = ins.mnemonic
            if ins.size == 1 or m == '.byte' or m == '.short' or m == '.long':
                out.append((ins.address, ins.size, txt, 'DATA', None))
                continue
            if m.startswith('ldr') and '[pc' in ins.op_str:
                mm = re.search(r'\[pc, #(-?0x[0-9a-f]+|\d+)\]', ins.op_str)
                disp = int(mm.group(1), 0) if mm else 0
                la = ((ins.address + 4) & ~3) + disp
                if pa <= la <= pa + len(c) - 4:
                    val = struct.unpack_from('<I', c, la - pa)[0]
            elif m.startswith('adr'):
                mm = re.search(r'#(-?0x[0-9a-f]+|\d+)', ins.op_str)
                val = ((ins.address + 4) & ~3) + int(mm.group(1), 0)
            elif m.startswith('movw'):
                r, imm = ins.op_str.split(', #')
                movw[r] = int(imm, 0)
            elif m.startswith('movt'):
                r, imm = ins.op_str.split(', #')
                if r in movw:
                    val = (int(imm, 0) << 16) | movw.pop(r)
            elif re.match(r'^(bl|blx|b|b\.w|b[a-z]{2}(\.w)?|cbn?z)$', m):
                mm = re.search(r'#(0x[0-9a-f]+)$', ins.op_str)
                if mm:
                    val = int(mm.group(1), 16)
            norm = PC_RE.sub('[pc,L]', ADDR_RE.sub('#A', txt))
            if m.startswith('movw') or m.startswith('movt'):
                norm = m + ' ' + ins.op_str.split(',')[0] + ', #K'
            out.append((ins.address, ins.size, txt, norm, val))
        self._dis[k] = out
        return out


def match(old, new, k, addr, w=14, k_new=None):
    """return (new_addr, score, window) for the instruction at addr in seg k"""
    a = old.dis(k)
    b = new.dis(k if k_new is None else k_new)
    idx = {x[0]: i for i, x in enumerate(a)}
    if addr not in idx:
        raise KeyError(f'seg{k} {addr:#x}: not an instruction boundary')
    i = idx[addr]
    lo, hi = max(0, i - w), min(len(a), i + w + 1)
    pat = [x[3] for x in a[lo:hi]]
    bn = [x[3] for x in b]
    best = []
    for j in range(len(bn) - len(pat) + 1):
        if bn[j + (i - lo)] != pat[i - lo]:
            continue
        sc = sum(1 for p, q in zip(pat, bn[j:j + len(pat)]) if p == q)
        best.append((sc, j))
    best.sort(reverse=True)
    if not best:
        return None, 0, len(pat), None
    sc, j = best[0]
    second = best[1][0] if len(best) > 1 else 0
    return b[j + (i - lo)][0], sc, len(pat), second


def refs(img, value, segs=None):
    out = []
    for k in (segs if segs is not None else range(len(img.segs))):
        if not img.segs[k]['code_sz']:
            continue
        for x in img.dis(k):
            if x[4] == value:
                out.append((k, x[0]))
    return out


def map_value(old, new, value, segs=None, near=0):
    """vote for the NEW value of an OLD constant; near > 0 also uses refs to value +- near"""
    votes = Counter()
    for k in (segs if segs is not None else range(len(old.segs))):
        if not old.segs[k]['code_sz'] or not new.segs[k]['code_sz']:
            continue
        for x in old.dis(k):
            v = x[4]
            if v is None or abs(v - value) > near:
                continue
            na, sc, n, second = match(old, new, k, x[0])
            if na is None or sc < n * 0.8 or sc == second:
                continue
            y = {e[0]: e for e in new.dis(k)}[na]
            if y[4] is not None:
                votes[y[4] - (v - value)] += 1
    return votes


def main(argv):
    if len(argv) < 4:
        raise SystemExit(__doc__)
    old, new = Img(argv[0]), Img(argv[1])
    if argv[2] == 'addr':
        k = int(argv[3])
        for a in argv[4:]:
            a = int(a, 16)
            na, sc, n, second = match(old, new, k, a)
            print(f'seg{k} {a:#010x} -> {na:#010x}  score {sc}/{n} (next best {second})' if na else f'{a:#x}: no match')
    elif argv[2] == 'value':
        for c in argv[3:]:
            c = int(c, 16)
            v = map_value(old, new, c)
            print(f'{c:#010x} -> ' + ', '.join(f'{x:#010x} x{n}' for x, n in v.most_common(4)))


if __name__ == '__main__':
    main(sys.argv[1:])
