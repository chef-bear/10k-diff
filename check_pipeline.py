# Sanity checks for every stage: ingestion -> pairing -> normalize -> sentences -> diff -> masking.
# Read-only: it calls your functions and prints what they produced. Nothing is stored.
#
#   python check_pipeline.py            # Ford, 5 filings
#   python check_pipeline.py AAPL 3     # any ticker / number of filings
#   python check_pipeline.py F 5 --refresh   # ignore the cache and re-download
#
# Records are cached in .cache/ after the first run so re-runs don't hit SEC again.

import os
import pickle
import re
import sys
from collections import Counter

from ingestion import read_risk_and_management
from text_comparison import (
    diff, is_numeric_only, make_pairs, mask_numbers, normalize_text,
    render_inline, sentences, similarity,
)

TICKER = sys.argv[1] if len(sys.argv) > 1 else "F"
N_FILINGS = int(sys.argv[2]) if len(sys.argv) > 2 else 5
REFRESH = "--refresh" in sys.argv
SAMPLES = 2      # example changes printed per category
CUT = 160        # max characters printed per example


def short(text: str, n: int = CUT) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[:n] + "..."


def words(text) -> int:
    return len(text.split()) if text else 0


def header(title: str):
    print(f"\n{'=' * 8} {title} {'=' * (60 - len(title))}")


# ---------------------------------------------------------------- 1. ingestion
header(f"1. INGESTION  {TICKER}, {N_FILINGS} filings")
cache = f".cache/{TICKER}_{N_FILINGS}.pkl"
if os.path.exists(cache) and not REFRESH:
    records = pickle.load(open(cache, "rb"))
    print(f"(loaded from {cache}; pass --refresh to re-download)")
else:
    records = read_risk_and_management(TICKER, N_FILINGS) or []
    os.makedirs(".cache", exist_ok=True)
    pickle.dump(records, open(cache, "wb"))

print(f"records returned: {len(records)} (asked for {N_FILINGS})")
years = [r["fiscal_year"] for r in records]
print(f"fiscal years: {years}")
print(f"sorted oldest->newest: {years == sorted(y or 0 for y in years)}")
dupes = [y for y, c in Counter(years).items() if c > 1]
if dupes:
    print(f"!! duplicate fiscal years: {dupes}")

for r in records:
    wc1a, wc7 = words(r["sections"]["1A"]), words(r["sections"]["7"])
    flags = []
    if wc1a < 1000: flags.append("1A short/missing")
    if wc7 < 1000: flags.append("7 short/missing")
    print(f"  FY{r['fiscal_year']} period={r['period_of_report']} filed={r['filing_date']} "
          f"{r['accession_no']} | 1A {wc1a:>6} w | 7 {wc7:>6} w"
          + (f"  !! {', '.join(flags)}" if flags else ""))

if records:
    r = records[-1]
    for sec in ("1A", "7"):
        text = r["sections"][sec] or ""
        print(f"  FY{r['fiscal_year']} Item {sec} starts: {short(text, 120)!r}")
        print(f"  FY{r['fiscal_year']} Item {sec} ends:   {short(text[-120:], 120)!r}")

# ---------------------------------------------------------------- 2. pairing
header("2. PAIRING")
pairs = make_pairs(records)
print(f"pairs: {len(pairs)} (max possible {max(len(records) - 1, 0) * 2})")
for p in pairs:
    ok = "ok" if p.new_year == p.old_year + 1 else "!! NOT CONSECUTIVE"
    print(f"  Item {p.section:<2} FY{p.old_year}->FY{p.new_year} "
          f"{p.old_accession} -> {p.new_accession} {ok}")

# ---------------------------------------------------------------- 3-6. per pair
for p in pairs:
    header(f"{p.ticker} Item {p.section} FY{p.old_year}->FY{p.new_year}")

    # 3. normalization: how much did it change the text, and is anything odd left over?
    old_n, new_n = normalize_text(p.old_text), normalize_text(p.new_text)
    print(f"3. normalize: words {words(p.old_text)}->{words(old_n)} (old), "
          f"{words(p.new_text)}->{words(new_n)} (new)")
    leftovers = Counter(ch for ch in old_n + new_n if ord(ch) > 127)
    if leftovers:
        print(f"   non-ASCII chars left: {dict(leftovers.most_common(8))}")

    # 4. sentence splitting: fragments usually mean a bad split (abbreviations like Inc., No.)
    old_s, new_s = sentences(old_n), sentences(new_n)
    print(f"4. sentences: {len(old_s)} old, {len(new_s)} new")
    fragments = [s for s in old_s + new_s if len(s.split()) <= 3]
    print(f"   very short (<=3 words): {len(fragments)}  e.g. {[short(s, 40) for s in fragments[:5]]}")
    abbrev = [s for s in old_s + new_s if re.search(r"\b(?:Inc|Co|Corp|No|Ltd|Mr|Ms|Dr|vs)\.$", s)]
    print(f"   ending in an abbreviation (likely bad split): {len(abbrev)}"
          + (f"  e.g. {short(abbrev[0], 80)!r}" if abbrev else ""))

    # 5. sentence diff + similarity + masking
    changes = diff(old_s, new_s)
    kinds = Counter(c.kind for c in changes)
    replaces = [c for c in changes if c.kind == "replace"]
    for c in replaces:
        c.numeric_only = is_numeric_only(" ".join(c.old), " ".join(c.new))
    numeric = [c for c in replaces if c.numeric_only]
    real = [c for c in replaces if not c.numeric_only]
    sims = [similarity(" ".join(c.old), " ".join(c.new)) for c in real]
    edits = [c for c, s in zip(real, sims) if s >= 0.5]
    rewrites = [c for c, s in zip(real, sims) if s < 0.5]
    unchanged = max(len(old_s) - sum(len(c.old) for c in changes), 0)

    print(f"5. changes: {len(changes)} total | insert {kinds['insert']} | delete {kinds['delete']} "
          f"| replace {kinds['replace']}")
    print(f"   unchanged sentences: {unchanged}/{len(old_s)} "
          f"({100 * unchanged / max(len(old_s), 1):.0f}% of old text carried over)")
    print(f"   replace -> number-only {len(numeric)} | edit (sim>=0.5) {len(edits)} "
          f"| rewrite (sim<0.5) {len(rewrites)}")
    if sims:
        buckets = Counter(min(int(s * 10), 9) / 10 for s in sims)
        print(f"   similarity spread: {dict(sorted(buckets.items()))}")
    multi = [c for c in replaces if len(c.old) > 1 or len(c.new) > 1]
    print(f"   multi-sentence replace blocks: {len(multi)} "
          f"(largest {max((len(c.old) + len(c.new) for c in multi), default=0)} sentences)")

    # 6. samples: eyeball each category
    print("6. samples")
    for c in [c for c in changes if c.kind == "insert"][:SAMPLES]:
        print(f"   ADDED   {short(' '.join(c.new))}")
    for c in [c for c in changes if c.kind == "delete"][:SAMPLES]:
        print(f"   REMOVED {short(' '.join(c.old))}")
    for c in edits[:SAMPLES]:
        print(f"   EDITED  {short(render_inline(' '.join(c.old), ' '.join(c.new)), 240)}")
    for c in rewrites[:SAMPLES]:
        print(f"   REWRITE old: {short(' '.join(c.old))}")
        print(f"           new: {short(' '.join(c.new))}")
    # hidden by masking: check these are really just numbers
    for c in numeric[:SAMPLES]:
        print(f"   HIDDEN  {short(render_inline(' '.join(c.old), ' '.join(c.new)), 240)}")
        print(f"   masked  {short(mask_numbers(' '.join(c.new)))}")

header("DONE")
