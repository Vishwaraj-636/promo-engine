"""Load generator: fires N quotes against a running instance."""
import statistics
import json, time, urllib.request, concurrent.futures

BASE = "http://localhost:8000"
RULES = {
    "name": "demo",
    "rules": [
        {
            "id": "X",
            "priority": 1,
            "group": "g1",
            "type": "bogo",
            "params": {"buy_sku": "shirt", "get_sku": "cap"},
            "stackable": True,
        },
        {
            "id": "Y",
            "priority": 2,
            "group": "g1",
            "type": "percent_item",
            "params": {"sku": "shirt", "pct": 40},
            "stackable": True,
        },
    ],
}


def main(n=200):
    if n < 1:
        raise ValueError("n must be at least 1")
    urllib.request.urlopen(BASE + "/health").read()
    # publish
    req = urllib.request.Request(
        BASE + "/rulesets",
        data=json.dumps(RULES).encode(),
        headers={"Content-Type": "application/json"},
    )
    urllib.request.urlopen(req).read()
    cart = {
        "cart": [
            {
                "sku": "shirt",
                "category": "apparel",
                "unit_price": 2000,
                "qty": 2,
                "line_id": "l1",
            },
            {
                "sku": "cap",
                "category": "acc",
                "unit_price": 1000,
                "qty": 1,
                "line_id": "l2",
            },
        ],
        "context": {},
    }
    t0 = time.perf_counter()

    def one(_):
        start = time.perf_counter()
        r = urllib.request.Request(
            BASE + "/quotes",
            data=json.dumps(cart).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(r) as resp:
            resp.read()
            return time.perf_counter() - start

    with concurrent.futures.ThreadPoolExecutor(max_workers=50) as ex:
        durations = list(ex.map(one, range(n)))
    dt = time.perf_counter() - t0
    p95 = (
        statistics.quantiles(durations, n=20)[18]
        if len(durations) > 1
        else durations[0]
    )
    print(
        f"{n} quotes in {dt:.2f}s -> {n/dt:.0f} rps, p95: {p95*1000:.2f}ms"
    )


if __name__ == "__main__":
    main()
