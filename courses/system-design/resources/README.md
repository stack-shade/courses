# Resource library

Curated sources for the course. Primary sources come first. Each entry says why it is worth your time. Links were checked on 2026-11-29. Every lesson's "Further reading" section adds topic-specific sources.

## Books and courses

| Source | Why |
|---|---|
| [Designing Data-Intensive Applications](https://dataintensive.net/) (Kleppmann) | The best single book on data systems: replication, partitioning, transactions, consistency. Lessons 06-07, 11-12, 16-18. |
| [MIT 6.5840 Distributed Systems](https://pdos.csail.mit.edu/6.5840/) | Lectures, papers and labs (Raft, sharded KV). Lessons 16-17. |
| [Google SRE Book](https://sre.google/sre-book/table-of-contents/) | SLOs, monitoring, incident response and overload handling, from the team that coined the terms. Lessons 19-21. |
| [Google SRE Workbook](https://sre.google/workbook/table-of-contents/) | Practical companion, including multi-window burn-rate alerting. Lesson 19. |
| [Amazon Builders' Library](https://aws.amazon.com/builders-library/) | First-party articles on timeouts, retries, jitter, load shedding and static stability. Lessons 15, 21. |

## Standards and specifications

| Source | Why |
|---|---|
| [RFC 9110 HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110) | Methods, status codes, caching semantics. Lessons 04-05. |
| [RFC 9000 QUIC](https://www.rfc-editor.org/rfc/rfc9000) and [RFC 9114 HTTP/3](https://www.rfc-editor.org/rfc/rfc9114) | Transport behind HTTP/3. Lesson 04. |
| [RFC 8446 TLS 1.3](https://www.rfc-editor.org/rfc/rfc8446) | The handshake and its round trips. Lessons 04, 14. |
| [RFC 6749 OAuth 2.0](https://www.rfc-editor.org/rfc/rfc6749), [RFC 7636 PKCE](https://www.rfc-editor.org/rfc/rfc7636), [OpenID Connect Core](https://openid.net/specs/openid-connect-core-1_0.html) | Delegated authorization and identity. Lesson 14. |
| [W3C Trace Context](https://www.w3.org/TR/trace-context/) | How trace IDs propagate between services. Lesson 20. |

## Papers

| Source | Why |
|---|---|
| [In Search of an Understandable Consensus Algorithm (Raft)](https://raft.github.io/raft.pdf) | The Raft paper. Lesson 17. |
| [Dynamo: Amazon's Highly Available Key-value Store](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf) | Leaderless replication, quorums, consistent hashing. Lessons 12, 16. |
| [The Log-Structured Merge-Tree](https://www.cs.umb.edu/~poneil/lsmtree.pdf) | The original LSM paper. Lesson 07. |
| [The Tail at Scale](https://research.google/pubs/the-tail-at-scale/) | Why tail latency dominates in fan-out systems. Lessons 02, 15. |
| [Jepsen: Consistency Models](https://jepsen.io/consistency) | A clear map of consistency models with definitions. Lesson 16. |

## Official documentation

| Source | Why |
|---|---|
| [PostgreSQL documentation](https://www.postgresql.org/docs/current/) | Transactions, isolation, indexes, `EXPLAIN`. Lessons 06-07. |
| [SQLite query planner](https://www.sqlite.org/queryplanner.html) | A readable explanation of how indexes are used. Lab 03. |
| [Redis documentation](https://redis.io/docs/latest/) | Data structures, eviction policies, replication. Lesson 08. |
| [Apache Kafka documentation](https://kafka.apache.org/documentation/) | Logs, partitions, consumer groups, delivery semantics. Lesson 11. |
| [OpenTelemetry documentation](https://opentelemetry.io/docs/) | Vendor-neutral traces, metrics and logs. Lesson 20. |
| [OWASP Cheat Sheet Series](https://cheatsheetseries.owasp.org/) | Practical guidance on authentication, sessions and input handling. Lesson 14. |
| [MDN HTTP](https://developer.mozilla.org/en-US/docs/Web/HTTP) | Approachable HTTP reference. Lessons 04-05. |
| [Cloudflare Learning Center](https://www.cloudflare.com/learning/) | Clear explainers on DNS, CDNs, TLS and DDoS. Lessons 04, 14. |
| [AWS Well-Architected Framework](https://docs.aws.amazon.com/wellarchitected/) | Review questions by quality pillar. Lessons 02, 21, 28. |
| [Azure Architecture Center](https://learn.microsoft.com/en-us/azure/architecture/) | Cloud design patterns catalogue (outbox, saga, bulkhead and more). Lessons 18, 21. |

## Diagramming and documentation

| Source | Why |
|---|---|
| [C4 model](https://c4model.com/) | Context, container and component diagrams at the right level. Lessons 01, 28. |
| [Mermaid](https://mermaid.js.org/) | The diagram syntax used across this course. |
| [Slidev](https://sli.dev/) | The tool used for the lesson decks. |

## Engineering blogs

Read these for real-world case studies. Always check the date: architectures change.

- [Netflix Tech Blog](https://netflixtechblog.com/)
- [Cloudflare Blog](https://blog.cloudflare.com/)
- [Uber Engineering](https://www.uber.com/blog/engineering/)
- [Discord Blog](https://discord.com/blog)
- [Engineering at Meta](https://engineering.fb.com/)
- [Stripe Engineering](https://stripe.com/blog/engineering)
- [GitHub Engineering](https://github.blog/engineering/)

## Secondary overviews

Useful for review, not as primary sources: [System Design Primer](https://github.com/donnemartin/system-design-primer), [System Design 101](https://github.com/ByteByteGoHq/system-design-101).
