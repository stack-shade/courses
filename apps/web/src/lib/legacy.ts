import { paths } from "./paths";

/**
 * URLs of the previous site (removed in commit 7593866) that lived under
 * /courses/<course>/…, mapped to the closest page of the rebuilt course.
 */
const COURSE = "system-design";

const LESSONS: Record<string, string> = {
  "01-thinking-in-systems": "01-what-is-system-design",
  "02-requirements-and-capacity": "02-requirements-and-quality-attributes",
  "03-capacity-estimation": "03-back-of-the-envelope-estimation",
  "03-the-web-request": "04-how-a-request-travels",
  "04-latency-and-bottlenecks": "03-back-of-the-envelope-estimation",
  "05-web-request-dns": "04-how-a-request-travels",
  "06-transport-tls-http": "04-how-a-request-travels",
  "07-proxies-cdn-gateway": "12-load-balancing-and-traffic-management",
  "08-load-balancing": "12-load-balancing-and-traffic-management",
  "09-api-contracts": "05-api-design",
  "10-data-models": "06-data-modeling-and-database-choice",
  "11-storage-engines": "08-storage-engines-and-indexes",
  "12-indexing-query-plans": "08-storage-engines-and-indexes",
  "13-transactions-isolation": "07-transactions-and-isolation",
  "14-object-storage": "15-blob-storage-search-and-specialized-stores",
  "15-caching-patterns": "13-caching",
  "16-eviction-invalidation": "13-caching",
  "17-cache-failure-modes": "13-caching",
  "18-stateless-concurrency": "11-scaling-the-application-tier",
  "19-replication": "09-replication",
  "20-sharding-hashing": "10-partitioning-and-sharding",
  "21-hot-shards-migrations": "10-partitioning-and-sharding",
  "22-distributed-ids": "17-time-clocks-and-ordering",
  "23-queues-vs-streams": "14-asynchronous-messaging",
  "24-delivery-semantics": "14-asynchronous-messaging",
  "25-outbox-saga-cqrs": "20-distributed-transactions-and-event-pipelines",
  "26-search-pipelines": "15-blob-storage-search-and-specialized-stores",
  "27-stream-olap": "20-distributed-transactions-and-event-pipelines",
  "28-partial-failure": "16-partial-failure-timeouts-and-retries",
  "29-clocks-and-fencing": "17-time-clocks-and-ordering",
  "30-consistency-quorums": "18-consistency-models-and-cap",
  "31-cap-consensus-raft": "19-consensus-and-coordination",
  "32-distributed-coordination": "19-consensus-and-coordination",
  "33-reliability-overload": "21-reliability-slos-and-error-budgets",
  "34-observability-chaos": "22-observability",
  "35-security-identity": "24-security-architecture",
  "36-cloud-deployments": "25-deployment-and-evolution",
  "37-multi-region-finops": "26-multi-region-architecture",
  "38-problem-decomposition": "29-the-design-review-framework",
  "39-ai-systems-architecture": "27-architecture-styles",
  "40-system-evolution": "30-design-docs-and-adrs",
};

const CASES: Record<string, string> = {
  "01-url-shortener": "01-url-shortener",
  "03-rate-limiter": "02-rate-limiter",
  "04-notification-service": "04-notification-system",
  "05-news-feed": "05-news-feed",
  "06-chat-and-presence": "06-chat-system",
  "08-video-streaming": "09-video-streaming-platform",
  "09-search-autocomplete": "07-search-autocomplete",
  "10-ride-hailing": "10-ride-hailing-dispatch",
  "12-payment-ledger": "11-payment-system",
  "13-ticket-booking": "12-ticket-booking",
};

const LABS: Record<string, string> = {
  "01-capacity-estimation": "01-estimation-calculator",
  "06-cache-stampede": "02-cache-hit-ratio",
  "07-consistent-hashing": "04-consistent-hashing",
  "09-idempotent-dlq-worker": "05-retries-and-idempotency",
  "11-retry-storm-circuit-breaker": "05-retries-and-idempotency",
};

const PROJECTS: Record<string, string> = {
  "01-url-shortener-platform": "url-shortener-build",
  "02-notification-and-feed": "notification-platform",
  "03-multi-region-chat": "global-chat-design",
  "04-capstone": "capstone-design-doc",
};

export interface LegacyRedirect {
  from: string[];
  to: string;
}

/** Every legacy path we emit a redirect page for, relative to /courses/. */
export function legacyRedirects(isAvailable: (kind: string, slug: string) => boolean): LegacyRedirect[] {
  const course = paths.course(COURSE);
  const pick = (kind: string, slug: string, route: string) => (isAvailable(kind, slug) ? route : course);
  const out: LegacyRedirect[] = [
    { from: [], to: "/" },
    { from: [COURSE], to: course },
    { from: [COURSE, "glossary"], to: paths.glossary(COURSE) },
    { from: [COURSE, "practice"], to: course },
    { from: [COURSE, "resources"], to: course },
    { from: [COURSE, "learn"], to: course + "#curriculum" },
  ];
  for (const [a, b] of Object.entries(LESSONS)) out.push({ from: [COURSE, "learn", a], to: pick("lessons", b, paths.lesson(COURSE, b)) });
  for (const [a, b] of Object.entries(CASES)) out.push({ from: [COURSE, "case-studies", a], to: pick("case-studies", b, paths.caseStudy(COURSE, b)) });
  for (const [a, b] of Object.entries(LABS)) out.push({ from: [COURSE, "labs", a], to: pick("labs", b, paths.lab(COURSE, b)) });
  for (const [a, b] of Object.entries(PROJECTS)) out.push({ from: [COURSE, "projects", a], to: pick("projects", b, paths.project(COURSE, b)) });
  for (let i = 1; i <= 5; i++) {
    const n = String(i).padStart(2, "0");
    out.push({ from: [COURSE, "assessments", `checkpoint-${n}`], to: pick("checkpoints", String(i), paths.checkpoint(COURSE, i)) });
  }
  return out;
}

/** Best-effort mapping for any other /courses/<course>/… path (used by the 404 page). */
export const LEGACY_TABLE = { course: COURSE, lessons: LESSONS, cases: CASES, labs: LABS, projects: PROJECTS };
