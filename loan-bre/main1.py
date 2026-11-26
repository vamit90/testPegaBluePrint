import json
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import zen

app = FastAPI(
    title="Personal Loan BRE API",
    version="3.0"
)

RULES_DIR = Path(__file__).parent / "rules"

# Folder where all your .json decision files live (e.g., main rule + CompanyCategoryDecision.json)
RULES_DIR = "./rules"

# Points to the exact directory where this .py file lives
BASE_DIR = Path(__file__).resolve().parent
RULES_DIR = BASE_DIR / "rules"


def decision_loader(key: str) -> str:
    filename = key if key.endswith(".json") else f"{key}.json"
    file_path = RULES_DIR / filename
    # Return a UTF-8 string instead of bytes
    return file_path.read_text(encoding="utf-8")

#engine = zen.ZenEngine({
 #   "loader": {
  #      "type": "static",
   #     "content": load_rules_from_dir(RULES_DIR)
   # }
#})
engine = zen.ZenEngine({"loader": decision_loader})

class LoanApplicationRequest(BaseModel):
    application_id: str

    creditRating: str | None = None
    turnover: float | None = None

    isProfitable: bool = False
    isFortune500: bool = False
    isSubsidiaryOfSuperCatA: bool = False
    isSubsidiaryOfCatA: bool = False
    companyAge: int | None = None

    netSalary: float
    avg3MonthIncentive: float = 0
    annualBonus: float = 0
    fixedReimbursement: float = 0

    existingEMI: float = 0
    proposedEMI: float
    insr: float = 0  # Added so low-income (< 50k) FOIR rule has 'insr' available

    employmentType: str
    salaryMode: str

    totalEmploymentYears: float
    currentEmploymentYears: float

    confirmedEmployee: bool
    education: str

    loanAmount: float
    telePdCompleted: bool = True


class LoanDecisionResponse(BaseModel):
    application_id: str
    decision: str
    reason_code: str
    calculated_foir: float
    company_category: str | None = None
    appraised_income: float | None = None


@app.post(
    "/api/v1/evaluate-loan",
    response_model=LoanDecisionResponse
)
def evaluate_loan(payload: LoanApplicationRequest):
    try:
        appraised_income = (
            payload.netSalary
            + (payload.avg3MonthIncentive * 0.5)
            + ((payload.annualBonus / 12) * 0.5)
            + (payload.fixedReimbursement * 0.5)
        )

        foir = round(
            (payload.existingEMI + payload.proposedEMI) * 100 / appraised_income,
            2
        )

        decision_input = {
            "creditRating": payload.creditRating,
            "turnover": payload.turnover,
            "isProfitable": payload.isProfitable,
            "isFortune500": payload.isFortune500,
            "isSubsidiaryOfSuperCatA": payload.isSubsidiaryOfSuperCatA,
            "isSubsidiaryOfCatA": payload.isSubsidiaryOfCatA,
            "companyAge": payload.companyAge,
            "netSalary": payload.netSalary,
            "avg3MonthIncentive": payload.avg3MonthIncentive,
            "annualBonus": payload.annualBonus,
            "fixedReimbursement": payload.fixedReimbursement,
            "appraisedIncome": appraised_income,
            "foir": foir,
            "insr": payload.insr,
            "employmentType": payload.employmentType,
            "salaryMode": payload.salaryMode,
            "totalEmploymentYears": payload.totalEmploymentYears,
            "currentEmploymentYears": payload.currentEmploymentYears,
            "confirmedEmployee": payload.confirmedEmployee,
            "education": payload.education,
            "loanAmount": payload.loanAmount,
            "telePdCompleted": payload.telePdCompleted
        }

        # 2. Evaluate via engine.evaluate() using the filename stem (without .json)
        result = engine.evaluate("personal-loan-decision", decision_input)
        output = result.get("result", {})

        # Handle both nested {"companyCategory": {"companyCategory": "AAA"}} and flat string
        raw_cat = output.get("companyCategory")
        company_cat = raw_cat.get("companyCategory") if isinstance(raw_cat, dict) else raw_cat

        return LoanDecisionResponse(
            application_id=payload.application_id,
            decision=output.get("decision", "DECLINED"),
            reason_code=output.get("reasonCode", "NO_MATCH"),
            calculated_foir=foir,
            appraised_income=output.get("appraisedIncome", appraised_income),
            company_category=company_cat
        )

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Rule evaluation failed: {str(exc)}"
        )
