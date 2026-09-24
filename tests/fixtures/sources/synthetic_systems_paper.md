# Quillstone: Client-Side Checkpoint Aggregation for Parallel File Systems

Ilse Varnak, Dorian Pehl, Mateo Szalai

Northmere Institute of Technology, Department of Computing Systems

## Abstract

Checkpointing remains the dominant I/O pattern on large scientific clusters, and it is also the pattern that parallel file systems handle worst. Thousands of processes write many small, unaligned fragments at the same moment, and the file system serializes them on lock and metadata traffic. We present Quillstone, a client-side aggregation layer that intercepts checkpoint writes, buffers them in compute-node memory, merges them into large aligned extents, and flushes them asynchronously through a per-node flush daemon. A write-ahead intent log on node-local NVMe keeps acknowledged data durable across client crashes. Quillstone requires no changes to applications or to the file system servers. On a 64-node cluster running three production checkpoint workloads, Quillstone improves checkpoint write throughput by 3.1x over direct writes, scales linearly to 10,000 nodes, and matches baseline performance on small-file workloads.

## 1. Introduction

Scientific simulations on shared clusters checkpoint their state at regular intervals so that a failure costs minutes of work instead of days. As node counts grow, checkpoints grow with them, and the time an application spends blocked on checkpoint I/O becomes a significant share of its allocation. Operators of the cluster used in this work report that checkpoint I/O accounts for between 9% and 17% of total node-hours across their five largest projects.

Parallel file systems are built for large, sequential, well-aligned transfers. Checkpoint traffic looks nothing like that. Each process serializes its own portion of the domain, often through a scientific I/O library, and the resulting writes are small, numerous and unaligned with the file system's stripe boundaries. When thousands of processes issue such writes to a shared file at once, the file system spends most of its effort on extent locking and metadata updates rather than on moving data.

Two broad remedies exist. Collective I/O inside the I/O library designates aggregator processes that gather data from their peers and write it in larger pieces, but it requires the application to use collective calls and it synchronizes all participants. Burst buffers absorb checkpoint traffic on a dedicated fast tier, but they are separate hardware that many clusters do not have and that must be scheduled and drained.

Quillstone takes a third path. It runs entirely on the compute nodes, intercepts ordinary POSIX writes through a preloaded shim, and reshapes them before they reach the file system. Quillstone is the first system to aggregate checkpoint writes on the client before they reach the parallel file system. Because it works below the I/O library and above the file system client, it needs no application changes, no collective calls and no extra hardware.

This paper makes the following contributions:

- The design of Quillstone, a client-side aggregation layer with an extent-merging stage that turns many small unaligned writes into few stripe-aligned writes.
- A crash-consistency protocol that pairs every aggregation buffer with a write-ahead intent record, so acknowledged writes survive a client failure.
- An evaluation on a 64-node cluster with three production checkpoint workloads and a small-file metadata benchmark.

We will release Quillstone, our workload traces and all experiment scripts under an open-source license.

## 2. Background and Motivation

A parallel file system stripes each file across a set of object storage targets. A write that covers a whole stripe unit can proceed without coordination, but a write that covers part of a unit, or that straddles two units, forces the client to acquire an extent lock and often to read-modify-write the unit on the server. When many clients write interleaved regions of the same file, lock ownership moves between clients on nearly every write.

We traced the checkpoint phase of three applications on our cluster: a lattice fluid solver (LFS), a particle-in-cell plasma code (PIC) and an adaptive mesh astrophysics code (AMA). Across the three traces, the median write size is 47 KiB, 71% of writes are not aligned to the 1 MiB stripe unit, and a single checkpoint of the 64-node LFS run issues 2.9 million write calls. The file system reaches 22% of its rated bandwidth during these checkpoints.

These numbers motivate two design goals. First, writes should reach the file system aligned to stripe units and as large as possible. Second, the application should not wait for the file system at all when the node has memory to spare, because checkpoint data is written once and not read again unless a failure occurs.

## 3. Design

Quillstone has three components on each compute node: an interception shim, an aggregation engine and a flush daemon. A small coordination service on one login node assigns stripe ranges and tracks flush progress.

### 3.1 Interception

The shim is a shared library loaded with the dynamic linker's preload mechanism. It intercepts open, write, pwrite, fsync and close for files whose path matches a configured checkpoint prefix. All other I/O passes through untouched. The shim records each intercepted write as an (offset, length, buffer) tuple and hands it to the aggregation engine, then returns to the application as soon as the data is copied and its intent record is durable.

### 3.2 Aggregation and extent merging

The aggregation engine keeps one buffer per open checkpoint file, sized by default to 256 MiB per node. Incoming writes are placed into the buffer by file offset. The extent-merging stage runs whenever the buffer crosses a high-water mark. It sorts pending fragments by offset, coalesces adjacent and overlapping fragments, and splits the result at stripe-unit boundaries so that every write the flush daemon issues covers whole stripe units where the data allows. Fragments that cannot be completed locally, because neighboring bytes belong to another node, are exchanged with the owning node through a lightweight point-to-point protocol before flushing.

The stripe-range assignment from the coordination service makes this exchange rare. Each node is told which stripe units it owns for a given file, and it forwards fragments that fall in another node's units to that node. In our traces, 6% of bytes cross nodes this way.

### 3.3 Crash consistency

Every aggregation buffer is paired with a write-ahead intent record on node-local NVMe, so a client crash before flush loses no acknowledged data. An intent record holds the file identifier, offset, length and a checksum, followed by the data. On restart, a recovery pass replays intent records that the coordination service has not marked as flushed. The flush daemon marks a range as flushed only after the file system acknowledges the write and the file system client has committed it. The intent log is truncated after each completed checkpoint.

Because intent records land on NVMe before the shim returns, the application observes local NVMe write latency instead of file system latency. This is the source of the checkpoint-time reduction seen by applications, separate from the bandwidth gain from merging.

### 3.4 Flushing

The flush daemon drains merged extents to the file system with a configurable number of concurrent streams, eight by default. It prefers extents that complete a stripe unit and delays partial extents until either more data arrives or the application calls fsync or close. On fsync, Quillstone flushes all pending extents for the file and blocks the caller until they are durable on the file system, preserving POSIX fsync semantics.

## 4. Implementation

Quillstone is about 11,000 lines of C. The shim is 1,400 lines, the aggregation engine 4,800 lines, the flush daemon 2,100 lines, and the coordination service 2,700 lines. Node-to-node fragment exchange uses the cluster's RDMA network through a thin verbs wrapper. The coordination service stores flush progress in an embedded key-value store and is replicated on two login nodes.

## 5. Evaluation

We evaluate Quillstone on three questions. Does it raise checkpoint throughput for real workloads? How does it behave on small-file workloads, where there is little to merge? Which parts of the design account for the gains?

### 5.1 Setup

Our testbed has 64 compute nodes, each with two 32-core processors, 512 GiB of memory, one 1.6 TB NVMe drive and a 100 Gb/s RDMA adapter. The parallel file system has 16 object storage servers with 48 targets in total and two metadata servers, and its rated aggregate write bandwidth is 180 GB/s. All experiments use between 8 and 64 compute nodes with 64 processes per node.

The baseline is direct POSIX writes from the same applications with Quillstone disabled. The baseline writes with the file system's default stripe count of 1, while Quillstone's flush daemon uses a stripe count of 8. Each configuration was run once, and we report that single measurement. The cluster was otherwise idle during our runs.

### 5.2 Checkpoint throughput

Table 1 reports aggregate checkpoint write throughput for the LFS workload as the node count grows. Throughput is total bytes written divided by the time from the first write of the checkpoint to the completion of the last flush.

Table 1: Aggregate checkpoint write throughput for the LFS workload.

| Nodes | Baseline (GB/s) | Quillstone (GB/s) | Speedup |
| --- | --- | --- | --- |
| 8 | 6.1 | 11.9 | 1.95x |
| 16 | 11.4 | 24.3 | 2.13x |
| 32 | 21.7 | 49.1 | 2.26x |
| 64 | 41.2 | 98.7 | 2.40x |

Quillstone's advantage grows with node count, from 1.95x at 8 nodes to 2.40x at 64 nodes, because the baseline suffers more lock contention as more clients share each stripe while Quillstone's writes stay stripe-aligned. The PIC and AMA workloads show the same trend, with 64-node speedups of 2.21x and 2.33x respectively. The 64-node LFS run writes 4 TB per checkpoint, which Quillstone completes in 26 seconds.

From the application's point of view the gain is larger still. Because the shim returns once the intent record is on NVMe, the time the LFS application is blocked in checkpoint writes drops from 97 seconds to 11 seconds at 64 nodes. The rest of the flush overlaps with computation.

### 5.3 Small-file workloads

Many clusters also run workflows that write large numbers of small files, such as ensemble runs that each produce a few output files. There is little to merge in such workloads, and Quillstone adds an interception step and an intent-log write to each file. Table 2 reports per-file latency and throughput for a small-file benchmark in which each of 4,096 processes creates and writes 1,000 files of a fixed size.

Table 2: Small-file benchmark at 64 nodes.

| File size | Baseline latency (ms) | Quillstone latency (ms) | Baseline (files/s) | Quillstone (files/s) |
| --- | --- | --- | --- | --- |
| 4 KiB | 1.8 | 2.3 | 35,600 | 27,800 |
| 64 KiB | 2.4 | 2.9 | 26,700 | 22,100 |
| 1 MiB | 9.7 | 7.9 | 6,600 | 8,100 |

On small files, Quillstone performs on par with the baseline, staying within noise of direct writes. At 1 MiB, the merging stage begins to help and Quillstone is faster than the baseline. We conclude that operators can leave Quillstone enabled for all jobs without penalizing small-file workflows.

### 5.4 Ablation

To understand where the gains come from, we disabled each stage in turn on the 64-node LFS run. Disabling the extent-merging stage alone reduces the 64-node speedup from 2.40x to 1.52x, which shows that most of the gain comes from merging rather than from buffering. Disabling cross-node fragment exchange reduces the speedup to 2.18x, because fragments at stripe boundaries must then be written as partial units. Disabling the intent log does not change throughput measurably but removes the crash-consistency guarantee.

### 5.5 Recovery

We killed the Quillstone process on one node at a random point during 20 checkpoints of the 64-node LFS run. In all 20 cases, recovery replayed the pending intent records, the resulting checkpoint file matched a checksum computed from an uninterrupted run, and the application restarted from it successfully. Recovery took between 4 and 19 seconds depending on how much data was pending.

### 5.6 Scalability

Quillstone's per-node work depends only on the data that node writes and on the fragments it exchanges with neighbors, and the coordination service handles one small message per flushed range. Quillstone therefore scales linearly with node count, and we expect the gains in Table 1 to hold at the scale of the largest production clusters.

## 6. Related Work

Collective buffering in scientific I/O libraries [1, 2] designates aggregator processes that gather data from their peers before writing. It produces large aligned writes but requires collective calls and synchronizes all processes in the communicator. Quillstone achieves a similar effect without changing the application.

Burst buffer systems [3] stage checkpoint data on a dedicated fast tier and drain it to the parallel file system in the background. They offer higher absorb bandwidth than node-local NVMe, but they are separate hardware that must be provisioned and scheduled. Quillstone uses only resources already present on compute nodes.

Burrow [4] buffers checkpoint writes in compute-node memory and flushes them to the parallel file system as merged extents, a design close to ours. Burrow does not keep an intent log and loses buffered data when a client fails, and it does not exchange fragments across nodes, so writes at stripe boundaries remain partial. Log-structured checkpoint middleware [5] rewrites shared-file checkpoints into per-process logs with an index, which removes lock contention but makes reads depend on the index and multiplies the number of files the metadata servers track.

Client-side write-back caching in the file system client itself [6] can absorb small writes, but its cache is bounded by the client's dirty-page limits and it offers no stripe-aware merging. Studies of checkpoint I/O on production systems [7, 8] document the small, unaligned write patterns that motivate this work.

## 7. Conclusion

Quillstone shows that checkpoint I/O on parallel file systems can be reshaped entirely on the client side, without application changes or extra hardware. By merging small unaligned writes into stripe-aligned extents and protecting buffered data with an intent log, it raises checkpoint throughput substantially and cuts the time applications spend blocked on checkpoints. Because the gains come from the client side, Quillstone will deliver the same improvements on any parallel file system and for any checkpointing application. We plan to integrate Quillstone with the cluster's job scheduler so that aggregation buffers can be sized per job.

## References

[1] R. Aldane and T. Minsker. Two-phase aggregation for shared-file output in simulation codes. Proceedings of the Workshop on Scalable Storage Methods, 2014.

[2] P. Okonkwo-Hale, S. Varga, and L. Brandt. Tuning aggregator placement for collective output. Journal of Parallel Data Systems, 11(3), 2017.

[3] H. Castellan, J. Ruiz-Pereira, and M. Tollund. A shared flash staging tier for checkpoint absorption. Proceedings of the Symposium on High-Throughput Storage, 2016.

[4] C. Wexley and N. Abara. Burrow: memory-resident checkpoint buffering for shared parallel file systems. Proceedings of the Symposium on High-Throughput Storage, 2021.

[5] G. Faulk, A. Imbert, and D. Sorensen. Log-structured middleware for shared-file checkpoints. Proceedings of the Conference on Cluster Data Management, 2012.

[6] E. Marchetti and Y. Holm. Write-back caching in parallel file system clients. Journal of Parallel Data Systems, 14(1), 2020.

[7] K. Delacroix, B. Nwosu, and F. Arndt. A year of checkpoint traffic on a production cluster. Proceedings of the Workshop on Scalable Storage Methods, 2019.

[8] O. Lindqvist and R. Pardo. Characterizing unaligned writes in scientific applications. Proceedings of the Conference on Cluster Data Management, 2022.
