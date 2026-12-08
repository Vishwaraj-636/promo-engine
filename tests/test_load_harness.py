import io
import threading
import time

from harness import load


def test_load_workload_has_thirty_lines_and_five_hundred_rules():
    cart = load.build_cart()
    rules = load.build_rules(5)

    assert len(cart["cart"]) == 30
    cart_skus = {line["sku"] for line in cart["cart"]}
    assert len(cart_skus) == 30
    assert len(rules) == 500
    assert len({rule["id"] for rule in rules}) == 500
    assert sum(rule["params"]["sku"] in cart_skus for rule in rules) == 30


def test_load_publishes_a_revised_ruleset_during_quote_dispatch(monkeypatch):
    events = []
    events_lock = threading.Lock()

    def publish_ruleset(_base_url, name, _discount_pct):
        if name == "load-test-midpoint":
            with events_lock:
                events.append((time.perf_counter(), "publish"))
            return 2
        return 1

    def quote(_base_url, _cart):
        with events_lock:
            events.append((time.perf_counter(), "quote"))
        return 0.001, 1

    monkeypatch.setattr(load, "publish_ruleset", publish_ruleset)
    monkeypatch.setattr(load, "quote", quote)
    monkeypatch.setattr(
        load.urllib.request, "urlopen", lambda *_args, **_kwargs: io.BytesIO()
    )

    load.run_load("http://test", rps=20, duration_seconds=0.2, workers=2)

    quote_times = [at for at, event in events if event == "quote"]
    publish_time = next(at for at, event in events if event == "publish")
    assert len(quote_times) == 4
    assert quote_times[0] < publish_time < quote_times[-1]
