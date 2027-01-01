import os
from dotenv import load_dotenv
from edgar import Company, set_identity


load_dotenv()

def read_risk_and_management(company_ticker: str, past_num_yrs: int) -> list:
    set_identity(os.getenv("email"))  
    company = Company(company_ticker)
    filings = company.get_filings(form="10-K",  amendments = False)
    
    if not filings:
        print("no 10k")
        return
    
    records = []

    for i in range(min(past_num_yrs, len(filings))):
        filing = filings[i]  

        try:
            tenk_current = filing.obj()
        except Exception as e:
            print(f"[{filing.accession_no}] could not parse 10-K: {e}")
            continue

        period = filing.period_of_report 
        label = f"{company_ticker} FY{str(period)[:4] if period else '?'} ({filing.accession_no})"

        risk_factors = tenk_current.risk_factors or None
        mdna = tenk_current.management_discussion or None

        if risk_factors is None and mdna is None:
            print(f"{label}: no Item 1A or Item 7 found, skipping")
            continue

        if risk_factors is None:
            print(f"{label}: no Item 1A (risk factors) found")
        if mdna is None:
            print(f"{label}: no Item 7 (MD&A) found")

        # length of filing check
        for name, text in (("Item 1A", risk_factors), ("Item 7", mdna)):
            if text is not None and len(text.split()) < 1000:
                print(f"{label}: {name} is only {len(text.split())} words, check extraction")

        record_per_filing = {
            "ticker": company_ticker.upper(),
            "cik": filing.cik,
            "accession_no": filing.accession_no,
            "fiscal_year": int(str(period)[:4]) if period else None,
            "period_of_report": str(period) if period else None,
            "filing_date": str(filing.filing_date),
            "sections": {
                "1A": risk_factors,  # None if missing
                "7": mdna,           # None if missing
            },
        }
        records.append(record_per_filing)

    records.sort(key=lambda r: r["fiscal_year"] or 0)

    return records

if __name__ == "__main__":
    result = read_risk_and_management("F", 5)
    for r in result or []:
        wc = {k: len(v.split()) if v else None for k, v in r["sections"].items()}
        print(f'{r["ticker"]} FY{r["fiscal_year"]} | filed {r["filing_date"]} | {r["accession_no"]} | 1A: {wc["1A"]} words | 7: {wc["7"]} words')