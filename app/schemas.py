from pydantic import BaseModel, Field
from typing import Literal

class UserCreate(BaseModel):
    name: str
    email: str
    phone: str

class WalletCreate(BaseModel):
    name: str = "Main wallet"

class MoneyRequest(BaseModel):
    amount_paise: int = Field(gt=0)
    wallet_id: int | None = None
    note: str | None = None

class PeerTransferRequest(MoneyRequest):
    source_wallet_id: int | None = None
    destination_wallet_id: int
    counterparty_name: str | None = None

class SystemAccountCreate(BaseModel):
    name: str
    account_type: Literal["cash_in", "cash_out", "fee_revenue"]

class StatementQuestion(BaseModel):
    question: str

class RiskRuleCreate(BaseModel):
    rule_name: str = Field(min_length=3, max_length=80)
    enabled: bool = True
    threshold_paise: int = Field(ge=0)
    action: Literal["FLAG", "HOLD", "REJECT"]


class RiskDecision(BaseModel):
    decision: Literal["release", "approve", "reject"]
    reason: str | None = Field(default=None, max_length=500)
