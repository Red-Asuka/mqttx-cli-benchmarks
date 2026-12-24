import json
import os
from unittest import TestCase
from unittest.mock import patch

from benchmark import Suite
from coverage_report import comparable
from endpoints import JsonStream, SubscriberExit
from scenarios import CASES, quantiles


class TestScenarios(TestCase):
    def test_coalesced_clean_json_and_eof(self):
        read, write = os.pipe()
        with os.fdopen(read, "rb") as source, os.fdopen(write, "wb") as dest:
            stream = JsonStream(source, "perf")
            for payload in ["a\n}\n", "b"]:
                obj = dict(topic="perf", packet=dict(qos=1), payload=payload)
                dest.write((json.dumps(obj, indent=2) + "\n").encode())
            dest.close()
            self.assertEqual(stream.receive()[0], "a\n}\n")
            self.assertEqual(stream.receive()[0], "b")
            with self.assertRaises(SubscriberExit):
                stream.receive()

    def test_cpu_requires_matching_complete_samples(self):
        base = dict(rate=10000, target=10000)
        self.assertTrue(comparable([base, dict(base, rate=9900)]))
        for delta in (dict(rate=9400), dict(rate=10600), dict(success=False),
                      dict(error="early exit"), dict(target=20000)):
            self.assertFalse(comparable([base, {**base, **delta}]))
        self.assertFalse(comparable([base]))

    def test_quantiles(self):
        self.assertEqual(quantiles(list(range(100, 0, -1))), dict(n=100, p50=50.5, p95=95, p99=99))

    def test_comparison_coverage(self):
        self.assertEqual(len(CASES), len({name for name, _, _ in CASES}))
        suite = Suite(type("Broker", (), {"port": "1883"})(), "compare", "/tmp")
        with patch.object(suite, "sample"), patch.object(suite, "startup"), \
             patch.object(suite, "correctness"), patch.object(suite, "record", suite.rows.append), \
             patch("benchmark.time.sleep"):
            suite.run()
        self.assertEqual(len(suite.rows), 42)
        for target in [50000, 100000]:
            order = [r["edition"] for r in suite.rows if r.get("target") == target and r["qos"] == 0]
            self.assertEqual(len(order), 6)
            self.assertEqual(order[0:2], order[2:4][::-1])
            self.assertEqual(order[0:2], order[4:6])
