import unittest
from pathlib import Path

from throughput.cli import EXIT_CLEAN, EXIT_FINDINGS, EXIT_INPUT_ERROR, main
from throughput.model import QueueSpec
from throughput.plan import TARGET_UTILIZATION, analyse, required_consumers

HERE = Path(__file__).resolve().parent.parent


def spec(arrival=20.0, consumers=4, batch=10, setup=0.5, per_message=0.05,
         retry=0.0, visibility=30, retention=345600):
    return QueueSpec("q", arrival, consumers, batch, setup, per_message, retry, visibility, retention)


def codes(plan):
    return sorted({finding.code for finding in plan.findings})


class CapacityTests(unittest.TestCase):
    def test_capacity_is_consumers_times_rate(self):
        plan = analyse(spec())
        self.assertAlmostEqual(plan.capacity_per_second, 4 * (10 / 1.0))

    def test_utilization_is_arrival_over_capacity(self):
        plan = analyse(spec(arrival=20.0, consumers=4))
        self.assertAlmostEqual(plan.utilization, 0.5)

    def test_retries_reduce_capacity(self):
        clean = analyse(spec(retry=0))
        lossy = analyse(spec(retry=25))
        self.assertLess(lossy.capacity_per_second, clean.capacity_per_second)

    def test_headroom_is_capacity_minus_arrival(self):
        plan = analyse(spec(arrival=20.0, consumers=4))
        self.assertAlmostEqual(plan.headroom_per_second, 20.0)

    def test_a_saturated_queue_is_flagged(self):
        plan = analyse(spec(arrival=100.0, consumers=1))
        self.assertTrue(plan.saturated)
        self.assertIn("QTP003", codes(plan))

    def test_the_visibility_advice_is_three_batches(self):
        plan = analyse(spec(batch=10, setup=0.5, per_message=0.05))
        self.assertAlmostEqual(plan.visibility_needed, 3.0)

    def test_a_backlog_drains_at_the_headroom(self):
        plan = analyse(spec(arrival=20.0, consumers=4), backlog=100.0)
        self.assertAlmostEqual(plan.drain_seconds, 5.0)

    def test_no_headroom_means_no_drain(self):
        plan = analyse(spec(arrival=100.0, consumers=1), backlog=10.0)
        self.assertEqual(plan.drain_seconds, float("inf"))

    def test_a_negative_backlog_is_refused(self):
        with self.assertRaises(ValueError):
            analyse(spec(), backlog=-1)


class RuleTests(unittest.TestCase):
    def test_a_healthy_queue_has_no_findings(self):
        self.assertEqual(codes(analyse(spec(arrival=10.0, consumers=6))), [])

    def test_qtp001_above_the_target(self):
        plan = analyse(spec(arrival=35.0, consumers=4))
        self.assertIn("QTP001", codes(plan))
        self.assertLess(plan.utilization, 1.0)

    def test_qtp002_when_visibility_is_short(self):
        plan = analyse(spec(batch=400, setup=0.5, per_message=0.1, visibility=30, arrival=1.0, consumers=8))
        self.assertIn("QTP002", codes(plan))

    def test_qtp004_for_a_batch_of_one_with_setup_cost(self):
        plan = analyse(spec(batch=1, setup=0.5, arrival=1.0, consumers=8))
        self.assertIn("QTP004", codes(plan))

    def test_a_batch_of_one_without_setup_is_not_flagged(self):
        plan = analyse(spec(batch=1, setup=0.0, arrival=1.0, consumers=8))
        self.assertNotIn("QTP004", codes(plan))

    def test_qtp005_for_heavy_retries(self):
        plan = analyse(spec(retry=15, arrival=5.0, consumers=6))
        self.assertIn("QTP005", codes(plan))

    def test_qtp006_when_the_backlog_outlives_retention(self):
        plan = analyse(spec(arrival=20.0, consumers=4, retention=60), backlog=5000.0)
        self.assertIn("QTP006", codes(plan))

    def test_findings_are_sorted_by_severity(self):
        plan = analyse(spec(arrival=100.0, consumers=1, batch=1, setup=0.5))
        self.assertEqual(plan.findings[0].severity, "high")

    def test_counts_and_filtering(self):
        plan = analyse(spec(arrival=100.0, consumers=1))
        self.assertGreaterEqual(plan.counts["high"], 1)
        self.assertTrue(plan.at_or_above("high"))
        self.assertEqual(plan.at_or_above("high")[0].code, "QTP003")


class RequiredConsumerTests(unittest.TestCase):
    def test_the_target_utilization_sizes_the_pool(self):
        needed = required_consumers(spec(arrival=10.0), target=0.5)
        self.assertEqual(needed, 2)

    def test_a_slower_consumer_needs_more_of_them(self):
        fast = required_consumers(spec(arrival=20.0, per_message=0.05), target=0.7)
        slow = required_consumers(spec(arrival=20.0, per_message=0.2), target=0.7)
        self.assertGreater(slow, fast)

    def test_at_least_one_consumer(self):
        self.assertEqual(required_consumers(spec(arrival=0.001), target=0.7), 1)

    def test_a_target_of_one_is_refused(self):
        with self.assertRaises(ValueError):
            required_consumers(spec(), target=1.0)

    def test_a_target_of_zero_is_refused(self):
        with self.assertRaises(ValueError):
            required_consumers(spec(), target=0.0)


class ReportTests(unittest.TestCase):
    def test_the_plan_serialises(self):
        payload = analyse(spec(arrival=100.0, consumers=1)).as_dict()
        self.assertEqual(payload["queue"], "q")
        self.assertTrue(payload["saturated"])
        self.assertEqual(payload["findings"][0]["code"], "QTP003")


class CliTests(unittest.TestCase):
    def test_the_sample_queue_is_over_capacity(self):
        code = main([str(HERE / "samples" / "queue.json"), "--backlog", "50000", "--fail-on", "high"])
        self.assertEqual(code, EXIT_FINDINGS)

    def test_json_output_is_clean(self):
        self.assertEqual(main([str(HERE / "samples" / "queue.json"), "--json"]), EXIT_CLEAN)

    def test_a_missing_file_is_an_input_error(self):
        self.assertEqual(main([str(HERE / "samples" / "nope.json")]), EXIT_INPUT_ERROR)

    def test_a_bad_target_is_an_input_error(self):
        self.assertEqual(
            main([str(HERE / "samples" / "queue.json"), "--target", "1.5"]),
            EXIT_INPUT_ERROR,
        )


if __name__ == "__main__":
    unittest.main()
