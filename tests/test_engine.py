import pytest
from app.engine import price_cart, CartLine, Rule, spread_discount

def rules():
    return [
        Rule(id="X", priority=1, group="g1", type="bogo", params={"buy_sku":"shirt","get_sku":"cap"}, stackable=True),
        Rule(id="Y", priority=2, group="g1", type="percent_item", params={"sku":"shirt","pct":40}, stackable=True),
    ]

def cart():
    return [CartLine(sku="shirt", category="apparel", unit_price=2000, qty=2, line_id="l1"),
            CartLine(sku="cap", category="acc", unit_price=1000, qty=1, line_id="l2")]

def test_greedy_wrong():
    q = price_cart(cart(), rules(), version=1)
    # best: 40% off both shirts = 1600 saving, cap full = 3400 total
    assert q.total == 3400, q.total
    assert q.discount == 1600

def test_determinism():
    q1 = price_cart(cart(), rules(), version=1)
    for _ in range(50):
        qi = price_cart(cart(), rules(), version=1)
        assert qi.total == q1.total
        assert qi.discount == q1.discount

def test_exclusivity():
    rs = [Rule(id="P", priority=1, group="g", type="percent_item", params={"sku":"shirt","pct":10}),
          Rule(id="Q", priority=2, group="g", type="percent_item", params={"sku":"shirt","pct":15})]
    c = [CartLine(sku="shirt", category="apparel", unit_price=2000, qty=1, line_id="l1")]
    q = price_cart(c, rs, version=1)
    assert q.total == 1700  # 15% off
    ids = [a["rule"] for a in q.applied]
    assert "Q" in ids and "P" not in ids

def test_spread_exact():
    c = [CartLine(sku="a", category="c", unit_price=1000, qty=1, line_id="l0"),
         CartLine(sku="b", category="c", unit_price=1000, qty=1, line_id="l1"),
         CartLine(sku="c", category="c", unit_price=1000, qty=1, line_id="l2")]
    out = spread_discount(c, 1000)
    assert sum(x["discount"] for x in out) == 1000
    assert [x["discount"] for x in out] == [333, 333, 334]

def test_spread_zero():
    c = [CartLine(sku="a", category="c", unit_price=1000, qty=1, line_id="l0")]
    out = spread_discount(c, 0)
    assert out[0]["discount"] == 0

def test_order_threshold():
    rs = [Rule(id="T", priority=1, group="order", type="order_threshold", params={"min_minor":5000,"amount":500})]
    c = [CartLine(sku="x", category="c", unit_price=3000, qty=2, line_id="l0")]
    q = price_cart(c, rs, version=1)
    assert q.discount >= 500

def test_bundle():
    rs = [Rule(id="B", priority=1, group="b", type="bundle", params={"skus":["shirt","cap"],"price":2500})]
    c = [CartLine(sku="shirt", category="a", unit_price=2000, qty=1, line_id="l1"),
         CartLine(sku="cap", category="b", unit_price=1000, qty=1, line_id="l2")]
    q = price_cart(c, rs, version=1)
    assert q.total == 2500

def test_fixed_item():
    rs = [Rule(id="F", priority=1, group="f", type="fixed_item", params={"sku":"shirt","amount":300})]
    c = [CartLine(sku="shirt", category="a", unit_price=2000, qty=2, line_id="l1")]
    q = price_cart(c, rs, version=1)
    assert q.discount == 600

def test_percent_cat():
    rs = [Rule(id="C", priority=1, group="c", type="percent_cat", params={"category":"a","pct":10})]
    c = [CartLine(sku="shirt", category="a", unit_price=2000, qty=1, line_id="l1")]
    q = price_cart(c, rs, version=1)
    assert q.total == 1800
