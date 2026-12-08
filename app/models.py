from sqlalchemy import Column, Integer, String, JSON, DateTime, Boolean, Text, func
from sqlalchemy import UniqueConstraint
from .db import Base

""" 
model - rulesets 
            -> id: primary key
            -> version
            -> name
            -> rules
            -> published
            -> created_at  
"""


class RuleSet(Base):
    __tablename__ = "rulesets"
    id = Column(Integer, primary_key=True)
    version = Column(Integer, unique=True, nullable=False, index=True)
    name = Column(String(120), nullable=False)
    rules = Column(JSON, nullable=False)
    published = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


""" 
model - quotes
            -> id: primary key
            -> quote_id
            -> cart
            -> context
            -> version
            -> total
            -> discount
            -> applied
            -> rejecteds
            -> line_discounts
            -> created_at
"""


class Quote(Base):
    __tablename__ = "quotes"
    id = Column(Integer, primary_key=True)
    quote_id = Column(String(64), unique=True, index=True)
    cart = Column(JSON, nullable=False)
    context = Column(JSON, nullable=False, default=dict)
    version = Column(Integer, nullable=False)
    total = Column(Integer, nullable=False)
    discount = Column(Integer, nullable=False)
    applied = Column(JSON, nullable=False, default=list)
    rejected = Column(JSON, nullable=False, default=list)
    line_discounts = Column(JSON, nullable=False, default=list)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


""" 
model - redemptions
            -> id: primary key
            -> customer_id
            -> rule_id
            -> redeemed_at
"""


class Redemption(Base):
    __tablename__ = "redemptions"
    id = Column(Integer, primary_key=True)
    customer_id = Column(String(64), index=True, nullable=False)
    rule_id = Column(String(64), nullable=False)
    redeemed_at = Column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("customer_id", "rule_id", name="_customer_rule_uc"),
    )
