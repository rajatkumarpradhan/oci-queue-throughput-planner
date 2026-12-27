# oci-queue-throughput-planner

Works out whether a queue's consumers can keep up with what producers send, and names the settings that quietly cost throughput.

A queue with four consumers looks fine until you count the batch: four consumers taking ten messages at a time at 50 ms each still spend 400 ms on setup per batch, and the retries take another slice. This tool reads a description of the queue and its consumers, reports the capacity and utilization, and flags the visibility timeout that lets two consumers work the same message. It does not call the Queue API.

## What it reports

```
$ python -m throughput.cli samples/queue.json --backlog 50000 --fail-on high
queue order-events: 42.00 messages/s arriving, 4 consumer(s) of 10 per batch
one batch takes 0.9s, so a consumer retires 11.11/s before retries
capacity 41.78/s, utilization 101%, headroom -0.22/s
consumers needed for 70% utilization: 6
visibility timeout should be at least 3s (configured 30s)

1 finding(s):
  high   QTP003  arrivals at 42.00/s against a capacity of 41.78/s, so the backlog only grows
```

Exit codes: `0` nothing at or above `--fail-on`, `2` something is, `1` the specification could not be read.

## The arithmetic

```
batch_seconds     = setup_seconds + batch_size * per_message_seconds
per_consumer_rate = batch_size / batch_seconds
capacity          = consumers * per_consumer_rate * (1 - retry_pct / 100)
utilization       = arrival_per_second / capacity
```

Consumers needed for a target utilization are `ceil(arrival / (per_consumer_rate * (1 - retry) * target))`, and a backlog drains at the headroom, so a queue with no headroom never drains it.

## Rules

| Code | Severity | What it catches |
| --- | --- | --- |
| QTP001 | medium | Utilization above the 70% target, so a spike becomes a backlog |
| QTP002 | high | Visibility timeout shorter than a batch takes, so messages get picked up twice |
| QTP003 | high | Arrivals faster than capacity, so the backlog only grows |
| QTP004 | low | A batch of one that pays the setup cost on every message |
| QTP005 | medium | Retries eating 10% or more of capacity |
| QTP006 | medium | A backlog that would take longer to drain than the retention window |

## The input

```json
{
  "name": "order-events",
  "arrival_per_second": 42,
  "consumers": 4,
  "batch_size": 10,
  "setup_seconds": 0.4,
  "per_message_seconds": 0.05,
  "retry_pct": 6,
  "visibility_seconds": 30,
  "retention_seconds": 345600
}
```

`--backlog` adds messages already waiting, and `--target` changes the utilization the pool is sized for. A batch above 1000, zero consumers, a retry rate of 100%, or a visibility timeout longer than retention stops the run.

## Terraform

`terraform/` creates the queue the plan describes, with the visibility timeout, retention, receive timeout and dead letter threshold as variables so the numbers in the plan are the numbers in the queue.

```
cd terraform
terraform init -backend=false
terraform validate
terraform test
```

`terraform test` runs nine cases against a mocked provider: the default queue with a dead letter threshold, the threshold set to zero to switch it off, and seven refusals (visibility of zero, visibility past twelve hours, retention past seven days, a receive timeout over thirty seconds, a threshold above twenty, a capitalised queue name, a compartment that is not an OCID).

## Deployment status

**Not deployed.** No queue in `terraform/` has been applied to a tenancy. CI plans against a mocked provider only, so there are no credentials and no OCI account involved. The numbers in `samples/` describe a fictional workload.

## Limits

- The model is steady state. It has no queueing theory in it: at 95% utilization a real queue has bursts and the backlog grows long before the average says it should.
- Per-message time is one number. A workload with a fast path and a slow path needs two runs, or a distribution instead of a mean.
- Retries are modelled as lost capacity, not as poison messages: QTP005 says the number is too high, not which message causes it.
- The plan says nothing about ordering. A FIFO queue with one consumer group has a different capacity story, and this tool does not tell it.
