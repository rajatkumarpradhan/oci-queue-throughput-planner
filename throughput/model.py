"""Read the queue specification and refuse anything it cannot trust."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


class QueueError(ValueError):
    """Raised when the queue specification cannot be read."""


@dataclass(frozen=True)
class QueueSpec:
    name: str
    arrival_per_second: float
    consumers: int
    batch_size: int
    setup_seconds: float
    per_message_seconds: float
    retry_pct: float
    visibility_seconds: int
    retention_seconds: int

    @property
    def batch_seconds(self) -> float:
        """How long one batch takes a single consumer, start to finish."""

        return self.setup_seconds + self.batch_size * self.per_message_seconds

    @property
    def per_consumer_rate(self) -> float:
        """Messages per second one consumer can retire, before retries."""

        return self.batch_size / self.batch_seconds if self.batch_seconds > 0 else 0.0


def _require(payload: dict, key: str, where: str):
    if key not in payload:
        raise QueueError(f"{where} is missing {key}")
    return payload[key]


def _positive(value, where: str, allow_zero: bool = False) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise QueueError(f"{where} is not a number") from exc
    if number < 0 or (number == 0 and not allow_zero):
        raise QueueError(f"{where} must be {'zero or ' if allow_zero else ''}greater than zero")
    return number


def load_spec(path: str | Path) -> QueueSpec:
    with open(path, encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise QueueError("the queue specification must be a JSON object")
    name = str(_require(payload, "name", "the queue"))
    batch_size = int(_positive(_require(payload, "batch_size", "the queue"), "batch_size"))
    if batch_size > 1000:
        raise QueueError("batch_size above 1000 is not a batch, it is a backlog")
    retry = _positive(payload.get("retry_pct", 0), "retry_pct", allow_zero=True)
    if retry >= 100:
        raise QueueError("retry_pct must stay below 100")
    spec = QueueSpec(
        name=name,
        arrival_per_second=_positive(_require(payload, "arrival_per_second", "the queue"), "arrival_per_second"),
        consumers=int(_positive(_require(payload, "consumers", "the queue"), "consumers")),
        batch_size=batch_size,
        setup_seconds=_positive(payload.get("setup_seconds", 0), "setup_seconds", allow_zero=True),
        per_message_seconds=_positive(_require(payload, "per_message_seconds", "the queue"), "per_message_seconds"),
        retry_pct=retry,
        visibility_seconds=int(_positive(_require(payload, "visibility_seconds", "the queue"), "visibility_seconds")),
        retention_seconds=int(_positive(_require(payload, "retention_seconds", "the queue"), "retention_seconds")),
    )
    if spec.visibility_seconds > spec.retention_seconds:
        raise QueueError("visibility_seconds cannot be longer than retention_seconds")
    return spec
