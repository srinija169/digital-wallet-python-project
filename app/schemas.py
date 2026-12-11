from pydantic import BaseModel, Field, EmailStr
from typing import Literal

class UserCreate(BaseModel):
    name: str
    email: str
    phone: str

class WalletCreate(BaseModel):
    name: str = "Main wallet"

class MoneyRequest(BaseModel):
    amount_paise: int = Field(gt=0)
    note: str | None = None

class PeerTransferRequest(MoneyRequest):
    destination_wallet_id: int
    counterparty_name: str | None = None

class SystemAccountCreate(BaseModel):
    name: str
    account_type: Literal["cash_in", "cash_out", "fee_revenue"]

class StatementQuestion(BaseModel):
    question: str
