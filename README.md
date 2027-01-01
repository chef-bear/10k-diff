# 10k-diff

Compare a company's 10-K filings year over year to see how its Risk Factors (Item 1A) and MD&A (Item 7) change.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file (never committed) with your SEC identity:

```
email=Your Name your@email.com
```

Run:

```bash
python text_comparison.py
```

## Pipeline

```
ingestion.py        -> one record per 10-K (metadata + Item 1A + Item 7)
text_comparison.py  -> pair consecutive years -> sentence/word diff
```

## Design decisions

**Data source**
- Filings come from SEC EDGAR via `edgartools`; it handles URLs, rate limits and section extraction.
- SEC requires a User-Agent with a name and email; it lives in `.env`, which is gitignored.
- Amendments (10-K/A) are excluded; they are often partial and lack Item 1A.

**Ingestion (`ingestion.py`)**
- One record per filing, not pre-built pairs; fetching and pairing are separate steps.
- Metadata (CIK, accession number, dates) comes from the `Filing` object, not the parsed `TenK`.
- Fiscal year = year of `period_of_report` (fiscal year end), never the filing date.
- A missing section is stored as `None`, so "not found" differs from "empty".
- A filing is kept if at least one section exists; skipped only if both are missing.
- One filing failing to parse skips that filing, not the whole run.
- Sections under 1,000 words are flagged as a likely extraction problem but still kept.
- Records are returned sorted oldest to newest; the pairing step does not rely on that order.

**Pairing (`text_comparison.py`)**
- Records are looked up by fiscal year; each year is paired only with year + 1.
- Gaps are reported, never bridged (no 2023 to 2025 comparisons).
- Duplicate fiscal years keep the later filing date and log it.
- One `Pair` per section, so a missing MD&A does not block the Risk Factors comparison.
- Each `Pair` carries ticker, section, both years and both accession numbers, enough to identify and store the diff.
- Pairing takes records as input (no fetching inside), so it can be tested offline and later fed from Postgres.
- Sections to compare are listed once in `SECTIONS`.
- Bad data is logged and skipped, not raised; move to `logging` as the project grows.

**Diffing**
- `difflib.SequenceMatcher` alignment, at sentence level and word level.
- Sentence level shows where text changed; word level shows what changed. The target output uses both: sentence diff, then word diff inside each replaced sentence.
- N filings give N-1 comparisons; fetch 11 filings for 10 years of changes.

**Planned**
- Normalize text before diffing (Unicode, whitespace, bullets, split hyphens).
- Mask or flag number-only changes in MD&A so figures do not drown out strategy changes.
- Detect moved paragraphs (similar delete + insert pairs).
- Postgres tables: `companies`, `filings`, `sections`, `diffs`, `diff_changes`, with unique keys so every stage can be re-run safely, and version columns for extractor/diff logic.
