"""Plan consumer throughput against the arrival rate on an OCI Queue.

The package reads a queue's configuration, works out what its consumers can
actually absorb, and reports the utilization, the backlog and the settings
that cause duplicate deliveries. It never calls the Queue API: the input is a
JSON description of the queue and its consumers.
"""

from .model import QueueError, QueueSpec, load_spec
from .plan import Finding, Plan, analyse, required_consumers

__all__ = [
    "Finding",
    "Plan",
    "QueueError",
    "QueueSpec",
    "analyse",
    "load_spec",
    "required_consumers",
]
