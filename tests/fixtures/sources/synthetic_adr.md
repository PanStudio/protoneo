# ADR-014: Event log storage for the fulfillment service

Status: Proposed

Deciders: Fulfillment platform team

## Context

The fulfillment service records every state change of a shipment (created, picked, packed, handed to carrier, delivered, returned) as an event. Today these events are written to a relational table in the service's primary database and read back by three consumers: the tracking API, the billing reconciler and the analytics export. Event volume has grown from about 2 million events per day a year ago to about 18 million per day now, and the sales forecast projects about 60 million per day within 18 months as two new regions come online.

The current table has three problems. Write latency on the primary database spikes during the evening pick wave, when event inserts compete with order updates. The billing reconciler and the analytics export both poll the table, which adds load and delays downstream processing by up to 15 minutes. And the new regions must read each other's events for cross-region returns, which the single-region database cannot serve.

We need an event log that absorbs the projected write volume, delivers events to consumers within seconds, and replicates across the two existing regions and the two new ones.

## Decision drivers

- Sustained write throughput of at least 1,500 events per second with headroom for peaks of 5x.
- Consumer delivery latency under 5 seconds at the 99th percentile.
- Cross-region availability of events for returns processing.
- Operating burden on a team of four engineers who also own the fulfillment service.
- Total monthly cost, including storage, compute and network.

## Considered options

### Option A: Partitioned append-only table in the existing PostgreSQL cluster

Move events to a dedicated, time-partitioned append-only table on a separate PostgreSQL instance, and deliver events to consumers through logical replication. Cross-region reads go through read replicas in each region.

Pros: the team already operates PostgreSQL, the migration is small, and transactional writes with order updates stay possible through an outbox pattern. Cons: logical replication to four regions adds operational work, and write throughput at 60 million events per day needs careful tuning of partition size and vacuum. Consumer latency depends on replication lag, which the team measured at 2 to 40 seconds under load.

### Option B: Managed log streaming service

Publish events to a managed, partitioned log streaming service offered by our cloud provider. Consumers subscribe to topics with their own offsets. The service provides built-in multi-region replication.

Pros: throughput and consumer fan-out are the service's core use case, delivery latency is under a second in the provider's published figures, and the provider operates brokers, upgrades and replication. Cons: the team has no production experience with the service, and replaying history beyond the retention window requires an archive to object storage that we must build.

### Option C: Self-hosted log cluster on Kubernetes

Run an open-source distributed log on the team's existing Kubernetes clusters, one cluster per region, with a mirroring process between regions.

Pros: full control over configuration and retention, no per-message pricing, and the same technology the data platform team already runs for clickstream. Cons: the team would operate a stateful distributed system on top of its current duties, broker upgrades and rebalancing are manual, and cross-region mirroring is a separate component to deploy and monitor.

## Trade-off summary

| Driver | Option A: PostgreSQL | Option B: Managed log | Option C: Self-hosted log |
| --- | --- | --- | --- |
| Throughput at 60M/day | Needs tuning | Meets | Meets |
| Consumer latency p99 | 2 to 40 s | Under 1 s | Under 2 s |
| Cross-region | Read replicas | Built in | Mirroring component |
| Operating burden | Low | Low | High |
| Estimated monthly cost | $2,900 | $1,700 | $3,400 |

## Decision

We choose Option B, the managed log streaming service. It is the only option that meets every decision driver without adding operating burden, and it is also the cheapest at an estimated $1,700 per month. The team will build a small archiver that copies each topic to object storage for replay beyond the seven-day retention window.

## Consequences

The tracking API, billing reconciler and analytics export will move from polling to subscriptions over two sprints. The primary database loses the event table and its write load. The team will need training on the managed service, which the provider offers at no cost. Replay beyond seven days goes through the object storage archive and is slower than a table scan.

## Appendix A: Cost estimate details

All estimates use list prices in the provider's current price sheet and the projected volume of 60 million events per day at an average event size of 16 KB, or about 28.8 TB per month of new data before replication.

Option A assumes one primary instance and three cross-region read replicas of the same size, plus storage for 90 days of events. Option C assumes three brokers per region on existing Kubernetes nodes, charged at the internal rate for node capacity, plus storage for seven days of events. The figures for Options A and C include inter-region data transfer for replicas and mirroring.

Option B assumes the provider's standard tier with seven-day retention and 12 partitions per topic. Cross-region replication in the managed service is billed as inter-region data transfer at $0.05 per GB for each destination region, and it is not included in the $1,700 figure. Replicating all events to the three other regions adds about 86 TB of transfer per month, or roughly $4,300 per month at the projected volume.

The archiver's object storage is estimated at $80 per month for Options B and C and is included in their figures.
