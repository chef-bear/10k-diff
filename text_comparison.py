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


old = read_risk_and_management("AAPL", 1)
new = read_risk_and_management("AAPL", 2)

for c in word_changes(old,new):
    print(c.kind, c.old, c.new, sep="\n", end="\n\n")
     
 
            