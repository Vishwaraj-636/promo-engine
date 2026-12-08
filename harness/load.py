"""Load generator: fires N quotes against a running instance."""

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
    t0 = time.time()

    def one(_):
        r = urllib.request.Request(
            BASE + "/quotes",
            data=json.dumps(cart).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(r) as resp:
            return resp.status

    with concurrent.futures.ThreadPoolExecutor(max_workers=50) as ex:
        res = list(ex.map(one, range(n)))
    dt = time.time() - t0
    print(
        f"{n} quotes in {dt:.2f}s -> {n/dt:.0f} rps, p95 approx {dt*1000/n*1.5:.1f}ms"
    )


if __name__ == "__main__":
    main()
