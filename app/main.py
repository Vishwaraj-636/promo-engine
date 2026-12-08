import uuid
from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from .db import Base, engine, get_db
from . import models, schemas
from .engine import price_cart, CartLine, Rule, spread_discount
from app import db

Base.metadata.create_all(bind=engine)
app = FastAPI(title="Promotion & Pricing Engine", version="1.0")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/rulesets")
def publish_ruleset(body: schemas.PublishRulesetIn, db: Session = Depends(get_db)):
    v = (db.query(func.max(models.RuleSet.version)).scalar() or 0) + 1
    rs = models.RuleSet(
        version=v,
        name=body.name,
        rules=[r.model_dump() for r in body.rules],
        published=True,
    )
    db.add(rs)
    db.commit()
    db.refresh(rs)
    return {"version": v, "id": rs.id}


@app.get("/rulesets/{version}")
def get_ruleset(version: int, db: Session = Depends(get_db)):
    rs = db.query(models.RuleSet).filter(models.RuleSet.version == version).first()
    if not rs:
        raise HTTPException(404, "ruleset not found")
    return {"version": rs.version, "name": rs.name, "rules": rs.rules}


@app.get("/rulesets/latest")
def latest_ruleset(db: Session = Depends(get_db)):
    rs = db.query(models.RuleSet).order_by(models.RuleSet.version.desc()).first()
    if not rs:
        raise HTTPException(404, "no ruleset published")
    return {"version": rs.version, "name": rs.name, "rules": rs.rules}


@app.post("/quotes")
def create_quote(body: schemas.QuoteIn, db: Session = Depends(get_db)):
    if body.version is None:
        rs = db.query(models.RuleSet).order_by(models.RuleSet.version.desc()).first()
    else:
        rs = (
            db.query(models.RuleSet)
            .filter(models.RuleSet.version == body.version)
            .first()
        )
    if not rs:
        raise HTTPException(404, "ruleset not found")
    rules = [Rule(**r) for r in rs.rules]
    cart = [
        CartLine(
            sku=l.sku,
            category=l.category,
            unit_price=l.unit_price,
            qty=l.qty,
            line_id=l.line_id,
        )
        for l in body.cart
    ]
    q = price_cart(cart, rules, rs.version, body.context)
    qid = "Q-" + uuid.uuid4().hex[:12]
    quote = models.Quote(
        quote_id=qid,
        cart=[l.model_dump() for l in body.cart],
        context=body.context,
        version=rs.version,
        total=q.total,
        discount=q.discount,
        applied=q.applied,
        rejected=q.rejected,
        line_discounts=q.trace[0]["line_discounts"],
    )
    db.add(quote)
    db.commit()
    return {
        "quote_id": qid,
        "version": rs.version,
        "total": q.total,
        "discount": q.discount,
        "applied": q.applied,
        "rejected": q.rejected,
        "rejection_reasons": q.rejection_reasons,
        "line_discounts": q.trace[0]["line_discounts"],
    }


@app.get("/quotes/{qid}/replay")
def replay_quote(qid: str, db: Session = Depends(get_db)):
    quote = db.query(models.Quote).filter(models.Quote.quote_id == qid).first()
    if not quote:
        raise HTTPException(404, "quote not found")
    rs = (
        db.query(models.RuleSet).filter(models.RuleSet.version == quote.version).first()
    )
    rules = [Rule(**r) for r in rs.rules]
    cart = [
        CartLine(
            sku=l["sku"],
            category=l["category"],
            unit_price=l["unit_price"],
            qty=l["qty"],
            line_id=l["line_id"],
        )
        for l in quote.cart
    ]
    q = price_cart(cart, rules, quote.version, quote.context)
    return {
        "quote_id": qid,
        "version": quote.version,
        "original_total": quote.total,
        "replayed_total": q.total,
        "match": q.total == quote.total,
    }


@app.post("/redeem")
def redeem(body: schemas.RedeemIn, db: Session = Depends(get_db)):
    from datetime import datetime, timedelta

    cutoff = datetime.utcnow() - timedelta(days=30)
    existing = (
        db.query(models.Redemption)
        .filter(
            models.Redemption.customer_id == body.customer_id,
            models.Redemption.rule_id == body.rule_id,
            models.Redemption.redeemed_at >= cutoff,
        )
        .first()
    )
    if existing:
        raise HTTPException(409, "already redeemed within 30 days")
    try:
        db.add(models.Redemption(customer_id=body.customer_id, rule_id=body.rule_id))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "already redeemed")
    return {
        "status": "redeemed",
        "customer_id": body.customer_id,
        "rule_id": body.rule_id,
    }


@app.get("/spread")
def spread(discount: int, lines: str):
    cart = []
    for i, part in enumerate(lines.split(",")):
        p, q = part.split("*")
        cart.append(
            CartLine(
                sku=f"s{i}",
                category="c",
                unit_price=int(p),
                qty=int(q),
                line_id=f"l{i}",
            )
        )
    out = spread_discount(cart, discount)
    return {"discount": discount, "lines": out, "sum": sum(x["discount"] for x in out)}
