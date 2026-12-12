<!-- layout: title -->
# Testing and responding safely
Use authorised checks, readable logs and a repeatable response process.

???
This module brings security testing into the software delivery process. We focus on safe, defensive work in systems you own or have explicit permission to assess.

---

<!-- layout: statement -->
# Permission comes before testing
A test plan defines the system, time window, methods, limits and contact.

???
A security test is not authorised merely because a system is public. Written scope protects the system owner and the tester, and it keeps testing focused.

---

<!-- layout: statement -->
# A defensive testing loop
flowchart LR
  S[Scope and permission] --> T[Test locally]
  T --> F[Record findings]
  F --> R[Prioritise risk]
  R --> X[Fix and retest]

???
The loop starts by defining boundaries and ends by verifying the fix. A finding is not closed just because a patch was merged; the original check must pass again.

---

<!-- layout: statement -->
# Static and dynamic checks
- Static analysis inspects code without running the application
- Dependency checks identify known vulnerable packages
- Dynamic checks observe a running system in an authorised environment

???
Each tool sees a different part of the risk. Use results as evidence to investigate, not as a substitute for understanding the code path and exposure.

---

<!-- layout: statement -->
# Findings need context
## A scanner result
- A signal that deserves investigation
- May be a false positive
- Needs a reproducible example
## A verified finding
- Affected component and version are known
- Impact and preconditions are documented
- A safe reproduction exists

???
A raw scanner result is not yet a useful engineering finding. The team needs to know whether the issue is real, what it affects and what evidence supports that conclusion.

---

<!-- layout: statement -->
# Logs should answer who, what and when
- Timestamp and request/correlation ID
- Actor or service identity
- Action, target and outcome
- Enough context to investigate, not secrets

???
Good logs support incident triage without copying passwords, tokens or personal data into a searchable system. Correlation IDs help connect events across services.

---

<!-- layout: statement -->
# A small safe CI check
Run dependency and test checks in a controlled workflow: npm audit --omit=dev, then npm test.

???
Review the report, verify the affected dependency path and test the proposed upgrade before shipping it. Do not run active tests against systems outside the approved scope.

---

<!-- layout: statement -->
# Triage in a stable order
- 1. Protect people and critical service availability
- 2. Preserve relevant evidence
- 3. Contain the issue within approved authority
- 4. Fix, validate and communicate

???
Incident response is coordinated work. Follow the organisation's runbook and escalation path; do not improvise destructive changes or investigate beyond your role.

---

<!-- layout: statement -->
# Check your judgement
Which evidence makes a finding actionable? Affected component, reproducible conditions, impact, and a suggested safe fix.

???
A useful report lets another engineer reproduce the issue and verify the remediation. Keep assumptions and uncertainty explicit.

---

<!-- layout: recap -->
# Test, document, fix and retest
Stay inside scope. Keep evidence useful and safe. Verify the fix.

???
Security quality improves when checks are part of ordinary development and the response process has clear owners. The goal is measurable risk reduction, not a large scanner report.
