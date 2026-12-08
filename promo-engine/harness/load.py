"""Send a controlled quote workload to a running instance."""
import argparse
import concurrent.futures
import json
import math
import statistics
import time
import urllib.request


BASE = "http://localhost:8000"
LINE_COUNT = 30
RULE_COUNT = 500
DEFAULT_RPS = 200
DEFAULT_DURATION_SECONDS = 10
REQUEST_TIMEOUT_SECONDS = 30


def build_cart():
    return {
        "cart": [
            {
                "sku": f"sku-{index:02d}",
                "category": "apparel",
                "unit_price": 1000 + index * 100,
                "qty": 1,
                "line_id": f"line-{index:02d}",
            }
            for index in range(LINE_COUNT)
        ],
        "context": {},
    }


def build_rules(discount_pct):
    rules = []
    for index in range(RULE_COUNT):
        sku = (
            f"sku-{index:02d}"
            if index < LINE_COUNT
            else f"unmatched-sku-{index:03d}"
        )
        rules.append(
            {
                "id": f"R{index:03d}",
                "priority": index,
                "group": "load-test",
                "type": "percent_item",
                "params": {"sku": sku, "pct": discount_pct},
                "stackable": True,
            }
        )
    return rules


def publish_ruleset(base_url, name, discount_pct):
    payload = {"name": name, "rules": build_rules(discount_pct)}
    request = urllib.request.Request(
        base_url + "/rulesets",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
        return json.loads(response.read())["version"]


def quote(base_url, cart):
    started_at = time.perf_counter()
    request = urllib.request.Request(
        base_url + "/quotes",
        data=json.dumps(cart).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
        result = json.loads(response.read())
    return time.perf_counter() - started_at, result["version"]


def run_load(base_url, rps, duration_seconds, workers):
    if rps < 1:
        raise ValueError("rps must be at least 1")
    if duration_seconds <= 0:
        raise ValueError("duration_seconds must be greater than 0")
    if workers < 1:
        raise ValueError("workers must be at least 1")

    with urllib.request.urlopen(
        base_url + "/health", timeout=REQUEST_TIMEOUT_SECONDS
    ) as response:
        response.read()

    initial_version = publish_ruleset(base_url, "load-test-initial", 5)
    cart = build_cart()
    request_count = math.ceil(rps * duration_seconds)
    started_at = time.perf_counter()
    publish_at = started_at + duration_seconds / 2

    def publish_midload():
        delay = publish_at - time.perf_counter()
        if delay > 0:
            time.sleep(delay)
        return publish_ruleset(base_url, "load-test-midpoint", 10)

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as publisher:
        publish_future = publisher.submit(publish_midload)
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            requests = []
            for index in range(request_count):
                scheduled_at = started_at + index / rps
                delay = scheduled_at - time.perf_counter()
                if delay > 0:
                    time.sleep(delay)
                requests.append(pool.submit(quote, base_url, cart))

            results = [request.result() for request in requests]
        midpoint_version = publish_future.result()

    elapsed = time.perf_counter() - started_at
    durations = [duration for duration, _ in results]
    versions = {}
    for _, version in results:
        versions[version] = versions.get(version, 0) + 1

    p95 = (
        statistics.quantiles(durations, n=20)[18]
        if len(durations) > 1
        else durations[0]
    )
    print(
        f"{len(results)} quotes in {elapsed:.2f}s -> "
        f"{len(results) / elapsed:.0f} completed rps, "
        f"target: {rps} rps, p95: {p95 * 1000:.2f}ms"
    )
    print(
        f"ruleset versions: initial={initial_version}, "
        f"mid-load={midpoint_version}; quote counts={versions}"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=BASE)
    parser.add_argument("--rps", type=int, default=DEFAULT_RPS)
    parser.add_argument(
        "--duration-seconds",
        type=float,
        default=DEFAULT_DURATION_SECONDS,
    )
    parser.add_argument("--workers", type=int, default=50)
    args = parser.parse_args()
    run_load(args.base_url.rstrip("/"), args.rps, args.duration_seconds, args.workers)


if __name__ == "__main__":
    main()
