import json
from pathlib import Path

import pytest
from app.engine import price_cart, CartLine, Rule, spread_discount


GOLDEN_CASES = json.loads(
    (Path(__file__).parents[1] / "harness" / "golden_carts.json").read_text(
        encoding="utf-8"
    )
)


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


def test_equal_savings_use_priority_then_rule_id_independent_of_input_order():
    cart = [CartLine("item", "c", 2000, 1, "line")]
    ruleset = [
        Rule("Z", 2, "z", "fixed_item", {"sku": "item", "amount": 500}),
        Rule("B", 1, "b", "fixed_item", {"sku": "item", "amount": 500}),
        Rule("A", 1, "a", "fixed_item", {"sku": "item", "amount": 500}),
    ]

    forward = price_cart(cart, ruleset, version=1)
    reverse = price_cart(cart, list(reversed(ruleset)), version=1)

    assert forward.applied == reverse.applied == [{"rule": "A", "saving": 500}]


def test_search_uses_node_budget_without_wall_clock_cutoff():
    cart = [CartLine("item", "c", 2000, 1, "line")]
    ruleset = [
        Rule(f"R{index:02}", index, f"g{index}", "fixed_item",
             {"sku": "item", "amount": 100 + index})
        for index in range(10)
    ]

    results = [price_cart(cart, ruleset, version=1, node_limit=20) for _ in range(5)]

    assert all(result.total == results[0].total for result in results)
    assert all(result.applied == results[0].applied for result in results)


def test_nth_visit_applies_only_on_the_configured_visit():
    rule = Rule(
        "N",
        1,
        "visits",
        "nth_visit",
        {"n": 3, "amount": 250},
    )
    cart = [CartLine("item", "c", 2000, 1, "line")]

    assert price_cart(cart, [rule], 1, {"visit_count": 1}).discount == 0
    assert price_cart(cart, [rule], 1, {"visit_count": 2}).discount == 250
    assert price_cart(cart, [rule], 1, {"visit_count": 3}).discount == 0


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


@pytest.mark.parametrize(
    "case",
    GOLDEN_CASES,
    ids=[f"{case['category']}-{index + 1}" for index, case in enumerate(GOLDEN_CASES)],
)
def test_golden_cart_totals(case):
    cart = [
        CartLine(
            sku=line["sku"],
            category=line["category"],
            unit_price=line["unit_price"],
            qty=line["qty"],
            line_id=f"{index}-{line['sku']}",
        )
        for index, line in enumerate(case["cart"])
    ]
    ruleset = [
        Rule(
            id=rule["id"],
            priority=rule.get("priority", 0),
            group=rule.get("group", "default"),
            type=rule["type"],
            params=rule["params"],
            stackable=rule.get("stackable", True),
        )
        for rule in case["rules"]
    ]

    quote = price_cart(cart, ruleset, version=1)

    assert quote.total == case["expected_total"]


def test_golden_pack_has_ten_cases_per_category():
    assert len(GOLDEN_CASES) == 40
    assert {
        category: sum(case["category"] == category for case in GOLDEN_CASES)
        for category in ("bogo", "exclusivity", "order_threshold", "bundle")
    } == {
        "bogo": 10,
        "exclusivity": 10,
        "order_threshold": 10,
        "bundle": 10,
    }


def test_unit_savings_stay_on_discounted_lines():
    cart = [
        CartLine("shirt", "apparel", 1000, 1, "shirt-line"),
        CartLine("cap", "accessories", 400, 1, "cap-line"),
        CartLine("other", "other", 3000, 1, "other-line"),
    ]
    rule = Rule(
        id="B",
        priority=1,
        group="bogo",
        type="bogo",
        params={"buy_sku": "shirt", "get_sku": "cap"},
    )

    quote = price_cart(cart, [rule], version=1)

    assert quote.trace[0]["line_discounts"] == [
        {"line_id": "shirt-line", "discount": 0},
        {"line_id": "cap-line", "discount": 400},
        {"line_id": "other-line", "discount": 0},
    ]


def test_order_savings_are_spread_separately_from_unit_savings():
    cart = [
        CartLine("item", "c", 1000, 1, "item-line"),
        CartLine("other", "c", 3000, 1, "other-line"),
    ]
    ruleset = [
        Rule(
            id="P",
            priority=1,
            group="item",
            type="percent_item",
            params={"sku": "item", "pct": 10},
        ),
        Rule(
            id="T",
            priority=2,
            group="order",
            type="order_threshold",
            params={"min_minor": 4000, "amount": 400},
        ),
    ]

    quote = price_cart(cart, ruleset, version=1)

    assert quote.discount == 500
    assert quote.trace[0]["line_discounts"] == [
        {"line_id": "item-line", "discount": 200},
        {"line_id": "other-line", "discount": 300},
    ]


def test_rejection_reasons_explain_exclusive_rule():
    cart = [CartLine("item", "c", 2000, 1, "item-line")]
    ruleset = [
        Rule(
            id="P",
            priority=1,
            group="same",
            type="percent_item",
            params={"sku": "item", "pct": 10},
        ),
        Rule(
            id="Q",
            priority=2,
            group="same",
            type="percent_item",
            params={"sku": "item", "pct": 15},
        ),
    ]

    quote = price_cart(cart, ruleset, version=1)

    assert quote.rejection_reasons == {"P": "exclusive_with Q"}
    assert quote.rejected == [{"rule": "P", "reason": "exclusive_with Q"}]
    assert quote.trace[0]["rejection_reasons"] == quote.rejection_reasons


def test_rejection_reasons_explain_lower_savings():
    cart = [CartLine("item", "c", 2000, 1, "item-line")]
    ruleset = [
        Rule(
            id="P",
            priority=1,
            group="first",
            type="percent_item",
            params={"sku": "item", "pct": 10},
        ),
        Rule(
            id="Q",
            priority=2,
            group="second",
            type="percent_item",
            params={"sku": "item", "pct": 15},
        ),
    ]

    quote = price_cart(cart, ruleset, version=1)

    assert quote.rejection_reasons == {"P": "worse_total"}


def test_inapplicable_rule_is_not_reported_as_group_conflict():
    cart = [CartLine("item", "c", 2000, 1, "item-line")]
    ruleset = [
        Rule(
            id="P",
            priority=1,
            group="same",
            type="percent_item",
            params={"sku": "missing", "pct": 10},
        ),
        Rule(
            id="Q",
            priority=2,
            group="same",
            type="percent_item",
            params={"sku": "item", "pct": 15},
        ),
    ]

    quote = price_cart(cart, ruleset, version=1)

    assert quote.rejection_reasons == {"P": "not_applicable"}
