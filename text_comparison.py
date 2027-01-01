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


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text)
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


if __name__ == "__main__":
    records = read_risk_and_management("F", 5)
    for p in make_pairs(records or []):
        n = len(sentence_changes(p.old_text, p.new_text))
        print(f"{p.ticker} Item {p.section} FY{p.old_year}->FY{p.new_year}: {n} sentence changes")
 
            