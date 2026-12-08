# Pricing engine

The promotion logic is implemented in `app/engine.py`.

## Data structures

- `CartLine` represents one cart row: SKU, category, unit price, quantity, and
  line ID.
- `CartUnit` represents one physical item expanded from a cart line.
- `Rule` carries an ID, type, parameters, priority, group, and stackable flag.
- `Quote` carries the calculated total and discount, rules applied or rejected,
  rejection reasons, ruleset version, and a trace containing per-line discounts.

Prices and discounts are integer minor currency units. `expand_units` creates
one unit for each item in each cart line.

## Supported rule types

| Type | Parameters | Behavior |
| --- | --- | --- |
| `percent_item` | `sku`, `pct` | Applies the percentage to each unused unit of the matching SKU. |
| `percent_cat` | `category`, `pct` | Applies the percentage to each unused unit in the matching category. |
| `fixed_item` | `sku`, `amount` | Applies the fixed amount to each unused unit of the matching SKU. |
| `bogo` | `buy_sku`, `get_sku` | Pairs matching buy and get units and discounts the cheapest eligible get units. |
| `bundle` | `skus` (list), `price` | Selects one unused unit per listed SKU and discounts the bundle by the difference from its listed price. |
| `order_threshold` | `min_minor`, optional `amount` | Eligible when the original cart total meets the minimum; `amount` is the discount. |
| `nth_visit` | `n`, optional `amount` | Eligible when context `visit_count` plus one equals `n`, or is already at least `n`; `amount` is the discount. |
| `once_30d` | optional `amount` | Eligible unless context `redeemed_30d` is true; `amount` is the discount. |

Unknown rule types produce no savings. The engine expects rule parameters to be
valid; the request schema accepts `params` as a general object and does not
validate each rule type's parameter shape.

## Rule selection

The engine searches combinations of unit-level rules, preventing a unit from
being consumed more than once. Unit-level rules in the same `group` are
mutually exclusive. It then adds at most one eligible order-level discount:
the eligible order-level rule with the largest positive `amount`.

The search is bounded by a 20 ms time limit and a 20,000-node limit, so it
returns the best combination it found before either limit is reached. The
current selection logic does not use a rule's `priority` or `stackable` field.
If total discounts exceed the cart total, the final total is clamped to zero
and the discount is capped at the cart total.

Order-level eligibility reads `visit_count` and `redeemed_30d` from the quote
context. It does not query redemption records; redemption persistence is
handled separately by the API.

## Per-line discount allocation

Unit-level savings are assigned to the line containing the discounted unit.
Bundle savings are apportioned across the selected bundle units by their
prices. Only order-level savings use `spread_discount`, which distributes the
discount in proportion to each line's `unit_price * qty` weight. Any minor-unit
remainder is allocated to lines with the largest fractional shares. When all
weights are zero, it distributes the discount evenly, assigning leftover units
to earlier lines. Empty carts produce an empty allocation.
