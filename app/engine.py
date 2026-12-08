from __future__ import annotations
import time
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Tuple



@dataclass
class CartLine:
    sku: str
    category: str
    unit_price: int
    qty: int
    line_id: str


@dataclass
class CartUnit:
    line_id: str
    sku: str
    category: str
    price: int
    index: int


@dataclass
class Rule:
    id: str
    priority: int
    group: str
    type: str
    params: Dict[str, Any]
    stackable: bool = True


@dataclass
class Quote:
    total: int
    discount: int
    version: int
    applied: List[Dict[str, Any]]
    rejected: List[Dict[str, Any]]
    trace: List[Dict[str, Any]]


def expand_units(cart):
    units = []
    idx = 0
    for ln in cart:
        for _ in range(ln.qty):
            units.append(CartUnit(ln.line_id, ln.sku, ln.category, ln.unit_price, idx))
            idx += 1
    return units



def rule_savings(rule, units, used):
    free = [u for u in units if u.index not in used]

    if rule.type == "percent_item":

        targets = [u for u in free if u.sku == rule.params["sku"]]

        if not targets:
            return 0, []

        pct = rule.params["pct"]
        return sum(u.price * pct // 100 for u in targets), [u.index for u in targets]

    if rule.type == "percent_cat":
        targets = [u for u in free if u.category == rule.params["category"]]

        if not targets:
            return 0, []

        pct = rule.params["pct"]
        return sum(u.price * pct // 100 for u in targets), [u.index for u in targets]

    if rule.type == "fixed_item":

        targets = [u for u in free if u.sku == rule.params["sku"]]

        if not targets:
            return 0, []

        return rule.params["amount"] * len(targets), [u.index for u in targets]

    if rule.type == "bogo":

        buy = [u for u in free if u.sku == rule.params["buy_sku"]]
        get = [u for u in free if u.sku == rule.params["get_sku"]]

        if not buy or not get:
            return 0, []

        n = min(len(buy), len(get))  # number of free units we can apply
        get_sorted = sorted(get, key=lambda u: u.price)[:n]  # get the cheapest n units
        sav = sum(
            u.price for u in get_sorted
        )  # savings is the sum of the prices of the free units
        consumed = [u.index for u in buy[:n]] + [u.index for u in get_sorted]
        return sav, consumed  # return savings and the indexes of the consumed units

    if rule.type == "bundle":
        skus = rule.params["skus"]
        chosen = []

        for s in skus:
            cands = [
                u
                for u in free
                if u.sku == s and u.index not in [x.index for x in chosen]
            ]
            # cands is a list of free units that match the current SKU and haven't been chosen yet.
            if not cands:
                return 0, []
            chosen.append(cands[0])
        price = rule.params["price"]
        sav = sum(u.price for u in chosen) - price
        if sav <= 0:
            return 0, []
        return sav, [u.index for u in chosen]

    if rule.type in ("order_threshold", "nth_visit", "once_30d"):
        return 0, []
    return 0, []


def eligible_order_level(rule, cart_total, ctx):
    if rule.type == "order_threshold":
        return cart_total >= rule.params["min_minor"]
    if rule.type == "nth_visit":
        return (
            ctx.get("visit_count", 0) + 1 == rule.params["n"]
            or ctx.get("visit_count", 0) >= rule.params["n"]
        )
    if rule.type == "once_30d":
       
        return not ctx.get("redeemed_30d", False)
    return False


def price_cart(cart, rules, version, ctx=None, time_limit_ms=20.0, node_limit=20000):
    ctx = ctx or {}
    units = expand_units(cart)
    base_total = sum(u.price for u in units)
    cart_total = base_total

    unit_rules = [
        r for r in rules if r.type not in ("order_threshold", "nth_visit", "once_30d")
    ]
    order_rules = [
        r for r in rules if r.type in ("order_threshold", "nth_visit", "once_30d")
    ]

    # precompute applicable unit rules
    rule_info = []
    for r in unit_rules:
        sav, consumed = rule_savings(r, units, set())
        if sav > 0:
            rule_info.append((r, sav, consumed))

    ol_candidates = [r for r in order_rules if eligible_order_level(r, cart_total, ctx)]
    for r in ol_candidates:
        r._ol_savings = r.params.get("amount", 0)

    best = {"savings": 0, "combo": [], "used": set()}
    start = time.time()
    nodes = [0]

    def search(i, used_set, chosen, savings):
        nodes[0] += 1
        if nodes[0] > node_limit:
            return
        if (time.time() - start) * 1000 > time_limit_ms:
            return
        # update best
        if savings > best["savings"]:
            best["savings"] = savings
            best["combo"] = list(chosen)
            best["used"] = set(used_set)
        if i >= len(rule_info):
            return
        # skip
        search(i + 1, used_set, chosen, savings)
        # apply
        r, base_sav, base_consumed = rule_info[i]
        # exclusivity: same group can't both apply
        if any(
            next((x.group for x in unit_rules if x.id == c), None) == r.group
            for c in chosen
        ):
            return
        sav, consumed = rule_savings(r, units, used_set)
        if sav > 0 and not (set(consumed) & used_set):
            chosen.append(r.id)
            search(i + 1, used_set | set(consumed), chosen, savings + sav)
            chosen.pop()

    search(0, set(), [], 0)

    # order-level: pick best single (they're mutually exclusive)
    ol_extra = 0
    ol_id = None
    for r in ol_candidates:
        if r._ol_savings > ol_extra:
            ol_extra = r._ol_savings
            ol_id = r.id
    if ol_id is not None:
        best["savings"] += ol_extra
        best["combo"].append(ol_id)

    # trace
    chosen_set = set(best["combo"])
    applied = [
        {
            "rule": rid,
            "saving": next((r._ol_savings if rid == ol_id else 0) for r in [None])
            or next((s for (rr, s, c) in rule_info if rr.id == rid), 0),
        }
        for rid in best["combo"]
    ]
    # simpler: recompute savings per applied
    applied = []
    for rid in best["combo"]:
        if rid == ol_id:
            applied.append({"rule": rid, "saving": ol_extra})
        else:
            s = next((s for (rr, s, c) in rule_info if rr.id == rid), 0)
            applied.append({"rule": rid, "saving": s})
    rejected = [
        {"rule": r.id, "reason": "not_applied"} for r in rules if r.id not in chosen_set
    ]

    total = base_total - best["savings"]
    if total < 0:
        total = 0
        best["savings"] = base_total

    line_discounts = spread_discount(cart, best["savings"])
    return Quote(
        total=total,
        discount=best["savings"],
        version=version,
        applied=applied,
        rejected=rejected,
        trace=[
            {
                "applied": applied,
                "rejected": rejected,
                "version": version,
                "line_discounts": line_discounts,
            }
        ],
    )


def spread_discount(cart, discount_minor):
    if discount_minor <= 0 or not cart:
        return [{"line_id": ln.line_id, "discount": 0} for ln in cart]
    weights = [ln.unit_price * ln.qty for ln in cart]
    total_w = sum(weights)
    if total_w == 0:
        n = len(cart)
        base = discount_minor // n
        rem = discount_minor - base * n
        return [
            {"line_id": cart[i].line_id, "discount": base + (1 if i < rem else 0)}
            for i in range(len(cart))
        ]
    raw = [discount_minor * w / total_w for w in weights]
    floors = [int(x) for x in raw]
    remainder = discount_minor - sum(floors)
    fracs = sorted(
        range(len(cart)), key=lambda i: (raw[i] - floors[i], i), reverse=True
    )
    for k in range(remainder):
        floors[fracs[k % len(fracs)]] += 1
    return [
        {"line_id": cart[i].line_id, "discount": floors[i]} for i in range(len(cart))
    ]
