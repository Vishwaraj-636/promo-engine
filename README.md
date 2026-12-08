# promo-engine

Promotion and pricing API built with FastAPI. It stores versioned rulesets,
quotes, and redemptions in PostgreSQL. Prices and discounts are integer minor
currency units.

## requirements.txt
- FastAPI = web framework
- uvicorn = server
- sqlalchemy = DB ORM
- psycopg = postgres driver
- pydantic = data validation
- pytest = tests
- httpx = test client

## Running locally

Install the requirements, make PostgreSQL available, set `DATABASE_URL` if the
default connection (`postgresql+psycopg://promo:promo@localhost:5432/promo`)
does not match your setup, then run:

```shell
uvicorn app.main:app --reload
```

The application creates its database tables when `app.main` is imported.

## docker-compose.yml
- db runs postgres in a container
- app builds from Dockerfile and connects to db
- healthcheck ensures app waits until DB is ready

## Dockerfile
- Slim python base, install deps first (cached layer), copy code, run uvicorn.

## app
### db.py
- engine = connection pool
- SessionLocal = factory for DB sessions
- get_db = FastAPI dependency that yields a session and closes it after request

### main.py
- `GET /health` checks that the API is responding.
- `POST /rulesets` publishes a ruleset with the next version; `GET /rulesets/{version}` and `GET /rulesets/latest` retrieve rulesets.
- `POST /quotes` prices a cart with a selected or latest ruleset and stores the quote; `GET /quotes/{qid}/replay` recalculates a saved quote.
- `POST /redeem` records a customer's redemption and rejects repeat redemptions of the same rule within 30 days.
- `GET /spread` allocates a supplied discount across cart lines.
- See [docs/app_main.md](docs/app_main.md) for endpoint details and request/response behavior.

### engine.py
- Expands each cart line by quantity so unit-level discounts can be applied without reusing a unit.
- Supports `percent_item`, `percent_cat`, `fixed_item`, `bogo`, `bundle`, `order_threshold`, `nth_visit`, and `once_30d` rules.
- Searches compatible rule combinations, prevents unit-level rules in the same group from stacking, and applies at most one eligible order-level discount. Search is limited to 20 ms or 20,000 nodes.
- Uses quote context values `visit_count` and `redeemed_30d` for order-level eligibility, then allocates discounts proportionally across lines.
- See [docs/app_enigine.md](docs/app_enigine.md) for rule parameters and selection behavior.

### models.py
#### rulesets (versioned rules)
   - id: primary key
   - version
   - name
   - rules
   - published
   - created_at
#### quotes (priced carts with version)
   - id: primary key
   - quote_id
   - cart
   - context
   - version
   - total
   - discount
   - applied
   - rejected
   - line_discounts
   - created_at
#### redemptions (once-per-30-days tracking)
   - id: primary key
   - customer_id
   - rule_id
   - redeemed_at

### schemas.py
Pydantic request models used to validate incoming data:
- `CartLineIn`: `sku`, `category`, `unit_price`, `qty`, and `line_id`
- `RuleIn`: `id` and `type`; `priority` defaults to `0`, `group` to `"default"`, `params` to an empty object, and `stackable` to `true`. The engine currently does not use `priority` or `stackable` when selecting rules.
- `PublishRulesetIn`: ruleset `name` and a list of `RuleIn` rules
- `QuoteIn`: a list of cart lines; `context` defaults to an empty object and `version` is optional
- `RedeemIn`: `customer_id` and `rule_id`; `branch` defaults to an empty string

