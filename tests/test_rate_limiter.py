import threading

from app.core.rate_limit import RateLimiter


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def make(max_requests=3, window=60):
    clock = FakeClock()
    return RateLimiter(max_requests, window, clock=clock), clock


def test_allows_up_to_the_limit_then_blocks():
    limiter, _ = make(max_requests=3)

    assert [limiter.hit("a") for _ in range(3)] == [None, None, None]
    assert limiter.hit("a") is not None


def test_blocked_request_reports_seconds_until_oldest_leaves_window():
    limiter, clock = make(max_requests=2, window=60)
    limiter.hit("a")            # t=1000
    clock.now += 10
    limiter.hit("a")            # t=1010

    clock.now += 20             # t=1030: o mais antigo sai em 1060, daqui a 30 s
    assert limiter.hit("a") == 30


def test_allows_again_after_the_window_passes():
    limiter, clock = make(max_requests=1, window=60)
    assert limiter.hit("a") is None
    assert limiter.hit("a") is not None

    clock.now += 60
    assert limiter.hit("a") is None


def test_window_slides_instead_of_resetting_all_at_once():
    limiter, clock = make(max_requests=2, window=60)
    limiter.hit("a")            # t=1000
    clock.now += 30
    limiter.hit("a")            # t=1030

    clock.now += 31             # t=1061: so o primeiro saiu da janela
    assert limiter.hit("a") is None      # libera uma vaga
    assert limiter.hit("a") is not None  # a segunda ainda esta ocupada


def test_keys_are_independent():
    limiter, _ = make(max_requests=1)

    assert limiter.hit("ana") is None
    assert limiter.hit("ana") is not None
    assert limiter.hit("bruno") is None


def test_blocked_requests_do_not_extend_the_block():
    limiter, clock = make(max_requests=1, window=60)
    limiter.hit("a")            # t=1000
    clock.now += 50
    assert limiter.hit("a") is not None  # bloqueado em t=1050, nao conta

    clock.now += 10             # t=1060: o primeiro saiu da janela
    assert limiter.hit("a") is None


def test_retry_after_is_at_least_one_second():
    limiter, clock = make(max_requests=1, window=60)
    limiter.hit("a")
    clock.now += 59.9

    assert limiter.hit("a") == 1


def test_reset_clears_everything():
    limiter, _ = make(max_requests=1)
    limiter.hit("a")

    limiter.reset()

    assert limiter.hit("a") is None


def test_never_lets_more_than_the_limit_through_with_threads():
    limiter = RateLimiter(max_requests=10, window_seconds=60)
    results = []

    def worker():
        for _ in range(20):
            results.append(limiter.hit("a"))

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert results.count(None) == 10
