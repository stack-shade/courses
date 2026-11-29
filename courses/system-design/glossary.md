# Glossary

Short definitions of the terms used in the course. The lesson in brackets teaches each term in depth.

| Term | Definition |
|---|---|
| ACID | Atomicity, consistency, isolation, durability: the guarantees a database transaction gives. [06] |
| ADR | Architecture decision record: a short document recording one decision, its context and its consequences. [28] |
| At-least-once delivery | A message is never lost but may be delivered more than once. Consumers must be idempotent. [11] |
| Availability | The fraction of time (or of requests) a system serves correctly. 99.9% allows about 43.8 minutes of downtime a month. [02] |
| Backpressure | A signal from a slow consumer that makes producers slow down instead of overflowing buffers. [10, 21] |
| B-tree | A balanced tree of fixed-size pages that most relational databases use for indexes. It updates pages in place. [07] |
| Bulkhead | Isolating resources (pools, threads, instances) so one failing dependency cannot exhaust everything. [21] |
| Burn rate | How fast a service is consuming its error budget relative to the SLO. A burn rate of 1 uses the budget exactly over the SLO window. [19] |
| Cache-aside | The application reads the cache, falls back to the database on a miss and then fills the cache. [08] |
| CAP theorem | During a network partition, a replicated system must choose between linearizable consistency and availability. [16] |
| CDC | Change data capture: streaming a database's committed changes, usually from its log, to other systems. [18] |
| CDN | Content delivery network: caches close to users that serve static and cacheable content. [04, 13] |
| Circuit breaker | A client-side guard that stops calling a failing dependency for a while and then probes it again. [15] |
| Consensus | Getting a group of nodes to agree on one value or one ordered log despite failures. Raft and Paxos solve it. [17] |
| Consistent hashing | Mapping keys and nodes onto a ring, so adding or removing a node moves only about 1/N of the keys. [12] |
| CQRS | Command query responsibility segregation: separate models for writes and reads. [18] |
| CRDT | Conflict-free replicated data type: a data structure whose replicas always merge to the same state. [16] |
| Dead-letter queue (DLQ) | Where messages go after they fail processing too many times, for inspection and replay. [11] |
| Durability | Once a write is acknowledged, it survives crashes. [02, 07] |
| Error budget | The amount of unreliability an SLO allows: 1 − SLO target. [19] |
| Event sourcing | Storing the sequence of state-changing events as the source of truth and deriving current state from it. [18] |
| Eventual consistency | If writes stop, all replicas eventually converge. It makes no promise about what a read sees meanwhile. [16] |
| Fencing token | A number that increases each time a lock or lease is granted. Storage rejects writes carrying an older token. [17] |
| Idempotency | Doing an operation twice has the same effect as doing it once. [05, 11] |
| Inverted index | A map from each term to the list of documents that contain it. Search engines are built on it. [13] |
| Jitter | Randomness added to retry delays so clients do not retry in synchronized waves. [15] |
| L4 / L7 load balancing | Balancing on transport-level connections (L4) or on application requests such as HTTP (L7). [09] |
| Latency percentile | p99 = 250 ms means 99% of requests finish within 250 ms. Percentiles show the tail; averages hide it. [02] |
| Lease | A lock that expires on its own after a set time. [17] |
| Linearizability | Every operation appears to take effect at one instant between its start and end, as if there were a single copy. [16] |
| Little's Law | L = λ × W: items in the system = arrival rate × time each item spends in it. [10] |
| Load shedding | Rejecting some work on purpose under overload, to keep serving the rest. [21] |
| LSM-tree | Log-structured merge tree: buffers writes in memory, flushes sorted files and compacts them in the background. [07] |
| mTLS | Mutual TLS: both client and server present certificates. [14] |
| OAuth 2.0 / OIDC | OAuth 2.0 delegates authorization with access tokens. OpenID Connect adds identity (authentication) on top. [14] |
| Outbox pattern | Writing an event to an outbox table in the same transaction as the state change, then publishing it from there. [18] |
| Partition (data) | A subset of a dataset stored and served independently. Also called a shard. [12] |
| Partition (network) | Some nodes cannot communicate with others even though each side is still running. [16] |
| Quorum | The minimum number of replicas that must take part. With N replicas, R + W > N makes read and write sets overlap. [16] |
| QPS | Queries (requests) per second. [03] |
| Raft | A consensus algorithm built around an elected leader that replicates a log to a majority. [17] |
| Read-your-writes | After a user writes, that same user's later reads see the write. [12, 16] |
| Replication lag | How far a follower is behind its leader. [12] |
| RPO / RTO | Recovery point objective (how much data you can lose) and recovery time objective (how long recovery can take). [21] |
| Saga | A long-running business transaction made of local transactions, with compensating actions on failure. [18] |
| SLI / SLO / SLA | Indicator (what you measure), objective (internal target), agreement (contract with consequences). [19] |
| Stampede | Many clients miss the same cache key at once and overload the backing store. Also called thundering herd. [08] |
| Stateless service | A service that keeps no client state between requests, so any instance can serve any request. [10] |
| Throughput | Work completed per unit of time. [03] |
| TLS | Transport Layer Security: encrypts and authenticates a connection. TLS 1.3 needs one round trip for a new handshake. [04] |
| Trace / span | A trace follows one request across services. Each span is one timed operation inside it. [20] |
| Two-phase commit (2PC) | An atomic commit protocol across participants. It blocks if the coordinator fails at the wrong moment. [18] |
| WAL | Write-ahead log: changes are appended to a durable log before data pages are modified. [07] |
| Write skew | An isolation anomaly where two transactions read overlapping data and write different rows, together breaking an invariant. [06] |
