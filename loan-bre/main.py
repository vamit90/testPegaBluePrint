import json
from pathlib import Path
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
import zen

app = FastAPI(title="Personal Loan BRE API", version="1.0.0")

# Load rule file at startup (in production, you can reload from DB/S3 dynamically)
RULE_FILE = Path(__file__).parent / "rules" / "personal_loan_rules.json"
engine = zen.ZenEngine()

with open(RULE_FILE, "r", encoding="utf-8") as f:
    decision = engine.create_decision(f.read())


# Request schema validated automatically by FastAPI
class LoanApplicationRequest(BaseModel):
    application_id: str = Field(..., example="APP-10023")
    age: int = Field(..., ge=18, le=100, example=32)
    credit_score: int = Field(..., ge=300, le=900, example=745)
    monthly_income: float = Field(..., gt=0, example=60000)
    existing_emi: float = Field(..., ge=0, example=12000)
    proposed_emi: float = Field(..., gt=0, example=8000)


# Response schema returned to your mobile app microservice
class LoanDecisionResponse(BaseModel):
    application_id: str
    decision: str
    reason_code: str
    calculated_foir: float
    rule_version: str = "v1.0"


@app.post("/api/v1/evaluate-loan", response_model=LoanDecisionResponse)
def evaluate_loan(payload: LoanApplicationRequest):
    try:
        # Calculate FOIR (Fixed Obligation to Income Ratio %)
        foir = round(((payload.existing_emi + payload.proposed_emi) / payload.monthly_income) * 100, 2)

        rule_input = {
            "age": payload.age,
            "credit_score": payload.credit_score,
            "monthly_income": payload.monthly_income,
            "foir": foir,
        }

        eval_result = decision.evaluate(rule_input)
        output = eval_result.get("result", {})

        return LoanDecisionResponse(
            application_id=payload.application_id,
            decision=output.get("decision", "MANUAL_REVIEW"),
            reason_code=output.get("reason_code", "NO_RULE_MATCHED"),
            calculated_foir=foir,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Rule evaluation failed: {str(exc)}")
