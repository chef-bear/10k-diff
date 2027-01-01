#sequence alignment diff

import difflib
import re
from dataclasses import dataclass, asdict
from ingestion import read_risk_and_management

@dataclass
class Change:
    kind: str       # "insert", "delete" or "replace"
    old: list[str]  # sentences from last year (empty for insert)
    new: list[str]  # sentences from this year (empty for delete)
  
    numeric_only: bool = False


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<![A-Z]\.[A-Z]\.)(?<=[.!?])\s+", text)
    return [s.strip() for s in parts if s.strip()]


def diff(a: list[str], b: list[str]) -> list[Change]:
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return [
        Change(tag, a[i1:i2], b[j1:j2])
        for tag, i1, i2, j1, j2 in sm.get_opcodes()
        if tag != "equal"
    ]


def sentence_changes(old: str, new: str) -> list[Change]:
    return diff(sentences(old), sentences(new))


def word_changes(old: str, new: str) -> list[Change]:
    return diff(old.split(), new.split())


def similarity(old: str, new: str) -> float:
    return difflib.SequenceMatcher(None, old.split(), new.split(), autojunk=False).ratio()

def word_ops(old: str, new: str) -> list[tuple[str, list[str], list[str]]]:
    a, b = old.split(), new.split()
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return [(tag, a[i1:i2], b[j1:j2]) for tag, i1, i2, j1, j2 in sm.get_opcodes()]

RED, GREEN, RESET = "\033[31m", "\033[32m", "\033[0m"


def mark_removed(words: list[str], color: bool) -> str:
    text = " ".join(words)
    return f"{RED}[-{text}-]{RESET}" if color else f"[-{text}-]"


def mark_added(words: list[str], color: bool) -> str:
    text = " ".join(words)
    return f"{GREEN}{{+{text}+}}{RESET}" if color else f"{{+{text}+}}"


def render_inline(old: str, new: str, color: bool = False) -> str:
    out = []
    for tag, old_words, new_words in word_ops(old, new):
        if tag == "equal":
            out.append(" ".join(old_words))
        elif tag == "delete":
            out.append(mark_removed(old_words, color))
        elif tag == "insert":
            out.append(mark_added(new_words, color))
        else:  
            out.append(mark_removed(old_words, color) + mark_added(new_words, color))
    return " ".join(out)

SECTIONS = ("1A", "7")


@dataclass
class Pair:
    ticker: str
    section: str        # "1A" or "7"
    old_year: int
    new_year: int       # always old_year + 1
    old_accession: str
    new_accession: str
    old_text: str
    new_text: str


def make_pairs(records: list[dict]) -> list[Pair]:
    by_year: dict[int, dict] = {}
    for r in records:
        year = r["fiscal_year"]
        if year is None:
            print(f"{r['ticker']} ({r['accession_no']}): no fiscal year, skipping")
            continue
        if year in by_year:
            # two 10-Ks claim the same year (e.g. a re-filing): keep the later one
            prev = by_year[year]
            keep = max(prev, r, key=lambda x: x["filing_date"])
            print(f"{r['ticker']} FY{year}: two 10-Ks ({prev['accession_no']}, {r['accession_no']}), keeping {keep['accession_no']}")
            by_year[year] = keep
        else:
            by_year[year] = r

    pairs = []
    last_year = max(by_year, default=None)
    for year in sorted(by_year):
        old, new = by_year[year], by_year.get(year + 1)
        if new is None:
            if year != last_year:
                print(f"{old['ticker']}: no FY{year + 1} to compare FY{year} with")
            continue

        for section in SECTIONS:
            old_text = old["sections"].get(section)
            new_text = new["sections"].get(section)
            if not old_text or not new_text:
                missing = f"FY{year}" if not old_text else f"FY{year + 1}"
                print(f"{old['ticker']} Item {section} FY{year}->FY{year + 1}: missing in {missing}, skipping")
                continue
            pairs.append(Pair(
                ticker=old["ticker"],
                section=section,
                old_year=year,
                new_year=year + 1,
                old_accession=old["accession_no"],
                new_accession=new["accession_no"],
                old_text=old_text,
                new_text=new_text,
            ))
    return pairs

CHAR_MAP = str.maketrans({
    # Standardize curly quotes & primes to straight quotes
    '\u2018': "'",  # ‘
    '\u2019': "'",  # ’
    '\u201a': "'",  # ‚
    '\u201b': "'",  # ‛
    '\u2032': "'",  # ′ (prime)
    '\u201c': '"',  # “
    '\u201d': '"',  # ”
    '\u201e': '"',  # „
    '\u201f': '"',  # ‟
    '\u2033': '"',  # ″ (double prime)
    # Normalize non-breaking & special spaces to regular space
    '\u00a0': ' ',  # Non-breaking space
    '\u200b': '',  # Zero-width space
    # Remove soft hyphens (invisible line-break hints)
    '\u00ad': '',
})

def normalize_text (original_text: str)->str:
    text = original_text.replace('\r\n', '\n').replace('\r', '\n')
    
    text = text.translate(CHAR_MAP)

    text = re.sub(
        r'\s*\n[ \t]*\d{1,3}[ \t]*\n\s*Item\s+\d+[A-Z]?\.[^\n]*\(Continued\)[ \t]*(?:\n\s*)?',
        ' ',
        text,
    )

    text = re.sub(r'([A-Za-z])[-‐‑]\s*\n\s*([a-z])', r'\1\2', text)

    text = re.sub(r'(?m)^[ \t]*[•▪▸◦●·\uf0b7*–—][ \t]*', '- ', text)

    text = re.sub(r'[ \t]+', ' ', text)

    text = re.sub(r'(?m) +$', '', text)

    text = re.sub(r'\n{3,}', '\n\n', text)

    return text.strip()



MONTHS = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?"
SCALE = r"(?:\s*(?:thousand|million|billion|trillion)\b)?"
NUMBER = r"\d[\d,]*(?:\.\d+)?"

MASK_RE = re.compile(
    r"(?P<protect>"
    r"\b(?:Items?|Sections?|Rules?|Notes?|Parts?|Tier|Level|Phase|Article|Chapter|Regulation)\s+\d+[A-Za-z]?(?:\(\w+\))*"
    r"|\b\d{1,2}-[A-Z]\b"          # form names: 10-K, 10-Q, 8-K, 20-F
    r"|\b401\(k\)"
    r"|\bCOVID-19\b"
    r"|\bS&P\s*500\b"
    r")"
    rf"|(?P<date>\b{MONTHS}\s+\d{{1,2}},\s+\d{{4}}\b|\b{MONTHS}\s+\d{{4}}\b)"   # December 31, 2024 / December 2024
    rf"|(?P<money>\(?\$\s?\(?{NUMBER}\)?{SCALE})"                                # $176.2 billion, ($12), $(12) million
    rf"|(?P<pct>\(?-?{NUMBER}\)?\s?(?:%|percent\b|percentage points?\b|basis points\b|bps\b))"
    r"|(?P<year>\b(?:19|20)\d{2}\b)"                                             # 2024, fiscal 2023
    rf"|(?P<num>\b{NUMBER}{SCALE})",                                             # 1,250 dealers, 4.2 million
)


def _mask_match(m: re.Match) -> str:
    if m.group("protect"):
        return m.group(0)                    # leave references untouched
    return f"<{m.lastgroup.upper()}>"        # e.g. <MONEY>, <PCT>, <YEAR>


def mask_numbers(text: str) -> str:
    masked = MASK_RE.sub(_mask_match, text)
    return " ".join(masked.split())          # ignore whitespace-only differences


def is_numeric_only(old: str, new: str) -> bool:
    return old != new and mask_numbers(old) == mask_numbers(new)



if __name__ == "__main__":
    records = read_risk_and_management("F", 5)
    for p in make_pairs(records or []):
        p.old_text = normalize_text(p.old_text)
        p.new_text = normalize_text(p.new_text)
        old_sentences = sentences(p.old_text)
        new_sentences = sentences(p.new_text)
        
       
        list_of_changes = diff(old_sentences, new_sentences)

        SHOW_NUMERIC = False
        for change in list_of_changes:
            if change.kind == "replace":
                change.numeric_only = is_numeric_only(" ".join(change.old), " ".join(change.new))
        n_numeric = sum(c.numeric_only for c in list_of_changes)
        print(f"\n=== {p.ticker} Item {p.section} FY{p.old_year} -> FY{p.new_year}: "
              f"{len(list_of_changes) - n_numeric} changes (+{n_numeric} number-only) ===")
   
        for change in list_of_changes:
            if change.numeric_only and not SHOW_NUMERIC:
                continue
            if change.kind == "insert":
                print("\nADDED:  ", " ".join(change.new))
                continue
            if change.kind == "delete":
                print("\nREMOVED:", " ".join(change.old))
                continue
        
            old_words = ' '.join(change.old)
            new_words = ' '.join(change.new)

       
            similarity_score = similarity(old_words, new_words)
           
            if similarity_score >= 0.5:
                print(f"\nEDITED (similarity {similarity_score:.2f}):", render_inline(old_words, new_words, color=True))
            else:
                print("\nREMOVED:", old_words)
                print("ADDED:  ", new_words)