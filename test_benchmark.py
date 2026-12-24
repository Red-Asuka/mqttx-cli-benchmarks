import unittest

from benchmark import delta
from broker import ACK, COMP, PUBLISH, CONNECT
from fetch import verify
from summary import aggregate, cpu_rows


def row(ed, rate, pair=1, **extra):
    return dict(case="publish", qos=0, target=10000, pair=pair, edition=ed,
                rate=rate, cpu_per_million=50, busy_pct=40, broker_cores=.25, **extra)


class TestBenchmarks(unittest.TestCase):
    def test_missing_or_failed_pair(self):
        items, skipped = aggregate([row("before", 9900), row("after", 9900, error="timeout"),
                                    row("before", 9950, pair=2)])
        self.assertEqual(items, [])
        self.assertEqual(len(skipped), 2)

    def test_rate_match(self):
        for a, b, ok in [(10000, 9960, True), (9000, 8999, False), (9500, 10000, False)]:
            items, _ = aggregate([row("before", a), row("after", b)])
            self.assertEqual(cpu_rows(items)[0] is not None, ok)
            self.assertEqual(items[0]["before"]["value"], a)

    def test_unmatched_pair_does_not_change_cpu_median(self):
        failed = row("after", 7200, pair=2)
        failed["cpu_per_million"] = 1000
        items, _ = aggregate([row("before", 9980), row("after", 9980),
                              row("before", 9900, pair=2), failed])
        self.assertEqual(items[0]["matched"], 1)
        self.assertEqual(cpu_rows(items)[0]["after"]["cpu"], 50)

    def test_external_counters(self):
        a = dict(at=1, scrape_ms=1, host=(100, 50, 0), cpu=1, broker=2,
                 counters={ACK: 10, PUBLISH: 10, CONNECT: 2, COMP: 0})
        b = dict(a, at=3, host=(500, 150, 0), cpu=1.5, broker=4,
                 counters={ACK: 509, PUBLISH: 510, CONNECT: 2, COMP: 0})
        stats = delta(a, b)
        self.assertEqual((stats["rate"], stats["busy_pct"], stats["broker_cores"]), (250, 75, 1))
        with self.assertRaises(RuntimeError):
            delta(a, dict(b, counters=dict.fromkeys(a["counters"], 0)))

    def test_reject_missing_or_mismatched_digest(self):
        for digest in (None, "sha256:deadbeef"):
            with self.assertRaises(ValueError):
                verify(b"wrong file", digest)
