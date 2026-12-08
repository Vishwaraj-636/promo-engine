# Design Document — Promotion & Pricing Engine (P3)

## Assumptions and implementation notes

- Prices, totals, and stored discounts use integer minor currency units.
  Proportional line allocation computes fractional shares and distributes the
  remaining minor units so non-empty cart allocations sum to the requested
  discount.
- A cart is a list of lines containing `sku`, `category`, `unit_price`, `qty`,
  and `line_id`.
- Rulesets are stored as JSON in one database row per version. Publishing
  inserts and commits a row; version allocation uses `MAX(version) + 1` and is
  not serialized across concurrent publishers.
- Quoting prices a cart and persists a quote snapshot; it does not redeem a
  promotion. Redeeming writes a redemption record.
- The engine seeks the lowest total. The implementation does not use rule
  priority or rule ID as tie-breakers: equal-savings combinations retain the
  first one found in the search, so input rule order matters.

## Component diagram

```text
Client
  -> FastAPI (/quotes, /rulesets, /redeem, /quotes/{id}/replay)
       -> PricingEngine (bounded search over applicable rules)
       -> PostgreSQL (rulesets, quotes, redemptions)

Harness (golden_carts.json, load.py)
  -> API
```

## Data model

- `rulesets`: `id` primary key, unique `version`, `name`, JSON `rules`,
  `published`, and `created_at`.
- `quotes`: unique `quote_id`, JSON `cart` and `context`, ruleset `version`,
  `total`, `discount`, JSON `applied`, `rejected`, and `line_discounts`, and
  `created_at`. The version is stored but is not declared as a database
  foreign key.
- `redemptions`: `customer_id`, `rule_id`, and `redeemed_at`, with an internal
  primary key. There is no uniqueness constraint on customer/rule pairs.

## Consistency model

- A quote records the version used to calculate it. Replay loads that version
  and reprices the saved cart and context; the endpoint reports whether the
  original and replayed totals match.
- The redemption endpoint checks for a matching record in the previous 30
  days, then inserts and commits a new record. The check and insert use the
  same database session, but without a row lock or uniqueness constraint,
  concurrent requests can both pass the check.
- Repeatability depends on the ordered inputs. If the search budget is reached,
  runtime conditions can affect how far the search proceeds and which
  best-so-far result is returned.

## Best-price rule selection

The engine precomputes applicable unit-level rules, then explores skip/apply
choices with a bounded depth-first search. A unit cannot be consumed by
overlapping rules, and two selected unit-level rules cannot share an
exclusivity group. After the unit-level search, the engine adds at most one
eligible order-level rule: the eligible rule with the highest configured
amount.

The search is limited to 20 ms or 20,000 recursive nodes. It returns the best
combination found before the limit, but has no greedy fallback and does not
guarantee that a global optimum was reached when the search is cut short.
Priority and `stackable` are currently not used by the selection logic.

## Failure modes and behavior

- **Search budget reached:** pricing returns the best result found so far; the
  implementation does not log the budget event.
- **Unknown or inapplicable rule:** it is not selected and appears in
  `rejected` with the `not_applicable` reason.
- **Applicable but rejected rule:** `rejection_reasons` explains whether it
  lost to a better total or conflicted with a selected rule group.
- **Previously redeemed rule:** a matching redemption found within 30 days
  produces HTTP `409`. Concurrent requests are not serialized.
- **Quote persistence:** pricing completes before the quote row is added and
  committed. Repeating `POST /quotes` creates a distinct quote; replaying a
  saved quote uses its ID and stored ruleset version.
- **Replay comparison:** the response compares totals; it does not assert that
  every field in the original trace is identical.

## Deliberately left out

- Authentication and authorization.
- Database locking or constraints for concurrent customer limits.
- A rule simulation endpoint.
- Redis caching or a compiled rule index.
- Partial-return refunds; line discount allocation is provided for integration
  by an order-management system.
