from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional


class CartLineIn(BaseModel):
    sku: str
    category: str
    unit_price: int
    qty: int
    line_id: str


class RuleIn(BaseModel):
    id: str
    priority: int = 0
    group: str = "default"
    type: str
    params: Dict[str, Any] = Field(default_factory=dict)
    stackable: bool = True


class PublishRulesetIn(BaseModel):
    name: str
    rules: List[RuleIn]


class QuoteIn(BaseModel):
    cart: List[CartLineIn]
    context: Dict[str, Any] = Field(default_factory=dict)
    version: Optional[int] = None


class RedeemIn(BaseModel):
    customer_id: str
    rule_id: str
    branch: str = ""
