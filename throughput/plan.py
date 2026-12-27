"""Work out capacity, backlog and the settings that cost duplicates."""

from __future__ import annotations

import math
from dataclasses import dataclass

from .model import QueueSpec

SEVERITIES = ("low", "medium", "high")
_RANK = {name: position for position, name in enumerate(SEVERITIES)}

RULES = {
    "QTP001": ("utilization is above the target", "medium"),
    "QTP002": ("visibility timeout is shorter than the batch", "high"),
    "QTP003": ("arrival is faster than the consumers can drain", "high"),
    "QTP004": ("a batch of one leaves throughput unused", "low"),
    "QTP005": ("retries eat a large share of capacity", "medium"),
    "QTP006": ("retention is shorter than the worst-case drain", "medium"),
}

TARGET_UTILIZATION = 0.70


@dataclass(frozen=True)
class Finding:
    code: str
    severity: str
    message: str

    def as_row(self) -> dict:
        return {"code": self.code, "severity": self.severity, "message": self.message}


@dataclass(frozen=True)
class Plan:
    spec: QueueSpec
    capacity_per_second: float
    utilization: float
    headroom_per_second: float
    visibility_needed: float
    drain_seconds: float
    findings: tuple[Finding, ...]

    @property
    def saturated(self) -> bool:
        return self.utilization >= 1.0

    @property
    def counts(self) -> dict[str, int]:
        counts = {name: 0 for name in SEVERITIES}
        for finding in self.findings:
            counts[finding.severity] += 1
        return counts

    def at_or_above(self, severity: str) -> list[Finding]:
        floor = _RANK[severity]
        return [item for item in self.findings if _RANK[item.severity] >= floor]

    def as_dict(self) -> dict:
        return {
            "queue": self.spec.name,
            "consumers": self.spec.consumers,
            "capacity_per_second": round(self.capacity_per_second, 3),
            "arrival_per_second": self.spec.arrival_per_second,
            "utilization": round(self.utilization, 3),
            "headroom_per_second": round(self.headroom_per_second, 3),
            "visibility_needed": round(self.visibility_needed, 1),
            "drain_seconds": round(self.drain_seconds, 1),
            "saturated": self.saturated,
            "counts": self.counts,
            "findings": [finding.as_row() for finding in self.findings],
        }


def required_consumers(spec: QueueSpec, target: float = TARGET_UTILIZATION) -> int:
    """Consumers needed to hold the arrival rate at the target utilization."""

    if target <= 0 or target >= 1:
        raise ValueError("the target utilization is a fraction between zero and one")
    per_consumer = spec.per_consumer_rate * (1 - spec.retry_pct / 100.0)
    if per_consumer <= 0:
        raise ValueError("a consumer with no capacity cannot serve any arrival rate")
    return max(1, math.ceil(spec.arrival_per_second / (per_consumer * target)))


def analyse(spec: QueueSpec, backlog: float = 0.0) -> Plan:
    """Capacity, utilization and the drain time for a backlog."""

    if backlog < 0:
        raise ValueError("a backlog cannot be negative")
    effective_rate = spec.per_consumer_rate * (1 - spec.retry_pct / 100.0)
    capacity = spec.consumers * effective_rate
    utilization = spec.arrival_per_second / capacity if capacity > 0 else float("inf")
    headroom = capacity - spec.arrival_per_second
    if headroom > 0:
        drain = backlog / headroom
    else:
        drain = float("inf")
    visibility_needed = spec.batch_seconds * 3.0

    findings: list[Finding] = []
    if utilization >= 1.0:
        findings.append(
            Finding("QTP003", RULES["QTP003"][1],
                    f"arrivals at {spec.arrival_per_second:.2f}/s against a capacity of "
                    f"{capacity:.2f}/s, so the backlog only grows")
        )
    elif utilization > TARGET_UTILIZATION:
        findings.append(
            Finding("QTP001", RULES["QTP001"][1],
                    f"utilization is {utilization * 100:.0f}%, above the {TARGET_UTILIZATION * 100:.0f}% "
                    f"target, which leaves {headroom:.2f}/s of headroom for a spike")
        )
    if spec.visibility_seconds < spec.batch_seconds:
        findings.append(
            Finding("QTP002", RULES["QTP002"][1],
                    f"visibility of {spec.visibility_seconds}s is shorter than the {spec.batch_seconds:.1f}s "
                    f"a batch takes, so a second consumer will pick the same messages up")
        )
    if spec.batch_size == 1 and spec.setup_seconds > 0:
        findings.append(
            Finding("QTP004", RULES["QTP004"][1],
                    "every message pays the setup cost on its own; a batch would amortise it")
        )
    if spec.retry_pct >= 10:
        findings.append(
            Finding("QTP005", RULES["QTP005"][1],
                    f"{spec.retry_pct:.0f}% of capacity goes on retries, which is a poison message "
                    f"or a timeout problem rather than a throughput one")
        )
    if drain != float("inf") and drain > spec.retention_seconds:
        findings.append(
            Finding("QTP006", RULES["QTP006"][1],
                    f"a {backlog:.0f} message backlog needs {drain:.0f}s to drain, longer than the "
                    f"{spec.retention_seconds}s retention, so messages expire before they are read")
        )

    findings.sort(key=lambda finding: (-_RANK[finding.severity], finding.code))
    return Plan(
        spec=spec,
        capacity_per_second=capacity,
        utilization=utilization,
        headroom_per_second=headroom,
        visibility_needed=visibility_needed,
        drain_seconds=drain,
        findings=tuple(findings),
    )
