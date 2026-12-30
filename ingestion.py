import os
from dotenv import load_dotenv
from edgar import Company, set_identity


load_dotenv()

def read_risk_and_management(company_ticker: str, past_num_yrs: int) -> dict:
    set_identity(os.getenv("email"))  
    company = Company(company_ticker)
    filings = company.get_filings(form="10-K",  amendments = False)
    
    if not filings:
        print("no 10k")
        return
    
    risk_factors_text_pairs = []
    management_discussion_text_pairs = []
    
    for i in range(past_num_yrs - 1):
        tenk_latest = filings[i].obj()
        tenk_prev = filings[i+1].obj()
        
        if  hasattr(tenk_latest, "risk_factors") and tenk_latest.risk_factors:
        # Extract only Item 1A (Risk Factors)
            risk_factors_text_pairs.append([tenk_latest.risk_factors, tenk_prev.risk_factors])

        else:
            print("no risk factors found or no 10k\n")
            continue

        if hasattr(tenk_latest, "management_discussion") and tenk_latest.management_discussion:
            management_discussion_text_pairs.append([tenk_latest.management_discussion,tenk_prev.management_discussion])

        else:
            print("no management discussion found or no 10k\n")
            continue
        
    return{"1A": risk_factors_text_pairs, "7":management_discussion_text_pairs}

if __name__ == "__main__":
    result = read_risk_and_management("F", 5)