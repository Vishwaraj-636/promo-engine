# API routes

The FastAPI application is defined in `app/main.py` and is titled **Promotion & Pricing Engine**.

## Health

### `GET /health`

Returns `{"status": "ok"}` when the application is responding.

## Rulesets

### `POST /rulesets`

Publishes a ruleset. The request body contains a `name` and a list of rules. The
server assigns the next integer version, stores the ruleset as published, and
returns its version and database ID:

```json
{"version": 1, "id": 1}
```

### `GET /rulesets/{version}`

Returns the requested ruleset's `version`, `name`, and `rules`. Returns `404`
when that version does not exist.

### `GET /rulesets/latest`

Returns the ruleset with the highest version. Returns `404` if no ruleset has
been published.

## Quotes

### `POST /quotes`

Accepts a cart, optional context, and optional ruleset version. If `version` is
omitted or null, the latest ruleset is used. A missing selected ruleset returns
`404`.

The response contains `quote_id`, `version`, `total`, `discount`, `applied`,
`rejected`, `rejection_reasons`, and `line_discounts`. Applied rules include
their savings; rejected rules include a reason such as `worse_total`,
`exclusive_with <rule_id>`, or `not_applicable`. Amounts are integer minor
currency units.

See `app/schemas.py` for the request field definitions.

### `GET /quotes/{qid}/replay`

Recalculates the stored cart with the ruleset version and context saved with
the quote. Returns `quote_id`, `version`, `original_total`, `replayed_total`,
and whether the totals match. Returns `404` if the quote does not exist.

## Redemption

### `POST /redeem`

Accepts `customer_id` and `rule_id` (and the optional `branch` field defined by
the request schema). Rejects a redemption when that customer has redeemed the
same rule within the last 30 days, returning `409`; otherwise records it and
returns `status: "redeemed"`. The current endpoint does not use `branch`.

## Discount allocation

### `GET /spread`

Accepts the integer query parameter `discount` and a comma-separated `lines`
parameter containing `price*quantity` entries, for example:
`/spread?discount=100&lines=500*1,250*2`.

Returns the requested discount, the allocated per-line discounts, and their
sum. The endpoint generates line IDs internally; see `spread_discount` in
`app/engine.py` for the allocation behavior.
