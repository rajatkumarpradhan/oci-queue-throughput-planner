import json
import os
import tempfile
import unittest
from pathlib import Path

from throughput.model import QueueError, QueueSpec, load_spec

HERE = Path(__file__).resolve().parent.parent


def write(payload):
    handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(payload, handle)
    handle.close()
    return handle.name


def base():
    return {
        "name": "orders",
        "arrival_per_second": 20.0,
        "consumers": 3,
        "batch_size": 10,
        "setup_seconds": 0.5,
        "per_message_seconds": 0.05,
        "retry_pct": 0,
        "visibility_seconds": 30,
        "retention_seconds": 345600,
    }


class LoadTests(unittest.TestCase):
    def test_reads_the_sample(self):
        spec = load_spec(HERE / "samples" / "queue.json")
        self.assertEqual(spec.consumers, 4)
        self.assertEqual(spec.batch_size, 10)
        self.assertAlmostEqual(spec.batch_seconds, 0.9)

    def test_reads_a_minimal_spec(self):
        spec = load_spec(write(base()))
        self.assertEqual(spec.retry_pct, 0.0)
        self.assertEqual(spec.name, "orders")

    def test_the_per_consumer_rate_uses_the_batch(self):
        spec = load_spec(write(base()))
        self.assertAlmostEqual(spec.per_consumer_rate, 10 / 1.0, places=6)

    def test_a_missing_key_is_refused(self):
        payload = base()
        del payload["consumers"]
        with self.assertRaisesRegex(QueueError, "missing consumers"):
            load_spec(write(payload))

    def test_zero_consumers_is_refused(self):
        payload = base()
        payload["consumers"] = 0
        with self.assertRaisesRegex(QueueError, "greater than zero"):
            load_spec(write(payload))

    def test_a_zero_batch_is_refused(self):
        payload = base()
        payload["batch_size"] = 0
        with self.assertRaisesRegex(QueueError, "greater than zero"):
            load_spec(write(payload))

    def test_an_absurd_batch_is_refused(self):
        payload = base()
        payload["batch_size"] = 5000
        with self.assertRaisesRegex(QueueError, "not a batch"):
            load_spec(write(payload))

    def test_a_retry_rate_of_a_hundred_is_refused(self):
        payload = base()
        payload["retry_pct"] = 100
        with self.assertRaisesRegex(QueueError, "below 100"):
            load_spec(write(payload))

    def test_visibility_longer_than_retention_is_refused(self):
        payload = base()
        payload["visibility_seconds"] = 400000
        with self.assertRaisesRegex(QueueError, "longer than retention"):
            load_spec(write(payload))

    def test_a_negative_setup_is_refused(self):
        payload = base()
        payload["setup_seconds"] = -1
        with self.assertRaisesRegex(QueueError, "setup_seconds"):
            load_spec(write(payload))

    def test_a_non_numeric_arrival_is_refused(self):
        payload = base()
        payload["arrival_per_second"] = "fast"
        with self.assertRaisesRegex(QueueError, "not a number"):
            load_spec(write(payload))


class PropertyTests(unittest.TestCase):
    def test_a_bigger_batch_amortises_the_setup(self):
        small = QueueSpec("q", 1, 1, 1, 1.0, 0.1, 0, 30, 100)
        big = QueueSpec("q", 1, 1, 20, 1.0, 0.1, 0, 30, 100)
        self.assertGreater(big.per_consumer_rate, small.per_consumer_rate)

    def test_more_messages_cost_more_time(self):
        spec = QueueSpec("q", 1, 1, 10, 0.0, 0.2, 0, 30, 100)
        self.assertAlmostEqual(spec.batch_seconds, 2.0)


if __name__ == "__main__":
    unittest.main()
