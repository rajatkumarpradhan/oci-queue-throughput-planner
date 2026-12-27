"""Command line entry point: read a queue spec, report the capacity plan."""

from __future__ import annotations

import argparse
import json
import sys

from .model import QueueError, load_spec
from .plan import SEVERITIES, TARGET_UTILIZATION, analyse, required_consumers

EXIT_CLEAN = 0
EXIT_INPUT_ERROR = 1
EXIT_FINDINGS = 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="throughput",
        description="Plan consumer throughput against the arrival rate on a queue.",
    )
    parser.add_argument("spec", help="JSON queue specification")
    parser.add_argument("--backlog", type=float, default=0.0, help="messages waiting now")
    parser.add_argument("--target", type=float, default=TARGET_UTILIZATION,
                        help="utilization to size for (default 0.7)")
    parser.add_argument("--fail-on", choices=SEVERITIES,
                        help="exit 2 when a finding at or above this severity exists")
    parser.add_argument("--json", action="store_true", help="print JSON instead of a table")
    return parser


def render(plan, needed: int) -> str:
    spec = plan.spec
    lines = [
        f"queue {spec.name}: {spec.arrival_per_second:.2f} messages/s arriving, "
        f"{spec.consumers} consumer(s) of {spec.batch_size} per batch",
        f"one batch takes {spec.batch_seconds:.1f}s, so a consumer retires "
        f"{spec.per_consumer_rate:.2f}/s before retries",
        f"capacity {plan.capacity_per_second:.2f}/s, utilization {plan.utilization * 100:.0f}%, "
        f"headroom {plan.headroom_per_second:.2f}/s",
        f"consumers needed for {TARGET_UTILIZATION * 100:.0f}% utilization: {needed}",
        f"visibility timeout should be at least {plan.visibility_needed:.0f}s "
        f"(configured {spec.visibility_seconds}s)",
        "",
    ]
    if not plan.findings:
        lines.append("no findings: capacity covers the arrival rate with room to spare")
        return "\n".join(lines)
    lines.append(f"{len(plan.findings)} finding(s):")
    for finding in plan.findings:
        lines.append(f"  {finding.severity:6} {finding.code}  {finding.message}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        spec = load_spec(args.spec)
        plan = analyse(spec, backlog=args.backlog)
        needed = required_consumers(spec, args.target)
    except (QueueError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_INPUT_ERROR

    if args.json:
        payload = plan.as_dict()
        payload["required_consumers"] = needed
        print(json.dumps(payload, indent=2))
    else:
        print(render(plan, needed))

    if args.fail_on and plan.at_or_above(args.fail_on):
        return EXIT_FINDINGS
    return EXIT_CLEAN


if __name__ == "__main__":
    raise SystemExit(main())
