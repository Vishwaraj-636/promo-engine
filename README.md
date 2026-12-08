# Promotion & Pricing Engine (P3)

A FastAPI service that prices carts against versioned promotion rules, stores
quotes, and returns the applied and rejected rules with a line-discount
allocation. Prices, totals, and persisted discounts are integer minor units.

See [docs/design.md](docs/design.md) for architecture and implementation
details.

## Run

With Docker Compose:

```bash
docker compose up --build
```

The API is available at <http://localhost:8000>, with interactive docs at
<http://localhost:8000/docs>.

For a local run, install dependencies, make PostgreSQL available, and set
`DATABASE_URL` if the default connection
(`postgresql+psycopg://promo:promo@localhost:5432/promo`) is not appropriate:

```bash
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

The application creates its tables when `app.main` is imported.
`create_all` does not migrate an existing schema. To start a disposable demo
with a fresh database volume, run `docker compose down -v` before starting it
again; this deletes all persisted demo data.

## Tests

```bash
python -m pytest -q
```

For a 10-second load run against a running service, the harness sends a
30-line cart with 500 rules at a target of 200 requests per second and
publishes a revised ruleset halfway through:

```bash
python -m harness.load
```

Use `--duration-seconds`, `--rps`, `--workers`, or `--base-url` to adjust the
run. The report includes completed throughput, p95 latency, and quote counts
by ruleset version.

## API

- `GET /health` — health check.
- `POST /rulesets` — publish a ruleset with the next version number.
- `GET /rulesets/{version}` and `GET /rulesets/latest` — retrieve rulesets.
- `POST /quotes` — price a cart using the requested or latest ruleset and
  persist the quote.
- `GET /quotes/{id}/replay` — reprice a saved quote with its stored ruleset
  version and report whether the totals match.
- `POST /redeem` — record a redemption; returns `409` if a matching redemption
  from the previous 30 days is found.
- `GET /spread?discount=N&lines=p*q,...` — allocate a discount across lines.

## Known limits

- Rule selection uses a deterministic bounded depth-first search with a
  20,000-node budget. If the budget is reached, it returns the best combination
  found so far; it does not guarantee a global optimum or use a greedy fallback.
- At most one eligible order-level rule is applied. Unit-level rules in the
  same group cannot stack. Equal-savings combinations use `(priority, rule ID)`
  as a deterministic tie-breaker. The `stackable` field is not used.
- A quote stores the ruleset version used to price it, but the database does
  not declare a foreign key from quotes to rulesets. Replay compares totals,
  not the full quote trace.
- Redemption checks the previous 30 days, but `redemptions` also has a
  lifetime unique constraint on each customer/rule pair. Newly initialized
  databases therefore allow only one redemption per pair, even after 30 days;
  requests for the same pair are not explicitly serialized.
- `nth_visit` redemption requires the request's `visit_count` to identify the
  visit immediately before the configured visit number. `once_30d` redemption
  is checked against persisted redemption records.
- Repeating `POST /quotes` creates a new quote; it is not an idempotency
  mechanism. There is no authentication or authorization.
- Line-discount allocation is a breakdown of the quote discount; the service
  does not integrate with an order-management or refund workflow.

## Possible next steps

- Compile a rule index to evaluate only rules matching cart SKUs and categories.
- Add property-based tests for discount spreading.
- Add a rule simulation endpoint for evaluating draft rules against historical
  carts.
- Add database migrations instead of relying on `create_all` for schema changes.
