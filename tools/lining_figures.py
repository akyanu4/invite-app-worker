"""Bakes lining (full-height) numbers into a font: '11' and '13' in a date set in capitals then stand as tall as
the capitals instead of the old-style figures that dip and shrink (Cormorant and EB Garamond default to those).
Points the digits of the font's character map at the glyphs its own 'lnum' feature would use, so it works on
any machine, with or without a text-shaping library.  Usage: python tools/lining_figures.py fonts/X.ttf ..."""
import sys
from fontTools.ttLib import TTFont


def lining(path):
    f = TTFont(path)
    gsub = f["GSUB"].table
    lk = set()
    for fr in gsub.FeatureList.FeatureRecord:
        if fr.FeatureTag == "lnum":
            lk.update(fr.Feature.LookupListIndex)
    sub = {}
    for i in lk:
        for st in gsub.LookupList.Lookup[i].SubTable:
            st = getattr(st, "ExtSubTable", st)
            if hasattr(st, "mapping"):
                sub.update(st.mapping)
    n = 0
    for t in f["cmap"].tables:
        for cp in range(0x30, 0x3A):
            g = t.cmap.get(cp)
            if g in sub:
                t.cmap[cp] = sub[g]
                n += 1
    f.save(path)
    return n


for p in sys.argv[1:]:
    print(p, lining(p), "digit entries now lining")
