<!-- layout: title -->
# Security Foundations
## Model risk before you build

- Events app review: can one attendee see another person’s private RSVP?
- Identify what matters, where trust changes, and what you are permitted to test.

???
A feature can work as designed and still expose information to the wrong person. A lightweight threat model helps the team make expectations and assumptions visible before choosing safeguards and tests.

---

<!-- layout: statement -->
# Four ideas to keep distinct

| Concept | Events app example |
|---|---|
| **Asset** | Private RSVP records |
| **Threat** | An attendee views someone else’s RSVP |
| **Vulnerability** | The server fails to check access to that RSVP |
| **Risk** | The likelihood and consequences of exposing attendance information |

???
Start with valuable data, accounts, services, and the ability to keep operating. A threat is a possible cause of harm, while a vulnerability is a weakness that may let the harm occur. Risk depends on the scenario and its context, not just a score.

---

<!-- layout: statement -->
# Find boundaries and interaction points

```mermaid
flowchart LR
    A["Attendee browser"] -->|"HTTP request"| W["Events web app"]
    O["Organizer browser"] -->|"HTTP request"| W
    W -->|"queries"| D[("RSVP database")]
    W -->|"notification request"| E["Email provider"]
    subgraph Org["Organization-controlled services"]
        W
        D
    end


**Attack surface:** pages and APIs, sign-in and recovery, admin tools, uploads, and integrations.

```
???
The diagram is a starting point, not a claim that every deployment has this exact design. Browsers and the email provider are outside the organization’s direct control, so the team should be clear about what crosses those boundaries and what it verifies.

---

<!-- layout: statement -->
# A lightweight threat-model workflow

1. Describe the system’s purpose and scope.
2. List users, actors, and important assets.
3. Map components, data flows, and trust boundaries.
4. Write plausible threat scenarios and identify weaknesses.
5. Choose safeguards and authorized tests.
6. Record assumptions, owners, evidence, and open questions.

**STRIDE** can prompt ideas: spoofing, tampering, repudiation, information disclosure, denial of service, and elevation of privilege. It does not prove completeness.

???
A useful first model can fit on a page and should connect scenarios to decisions. For each scenario, name the affected asset, possible weakness, impact, current safeguards, and a testable next action. Revisit the model when the design or deployment changes.

---

<!-- layout: statement -->
# Worked example: private RSVP access

| Scenario | Useful safeguard and question |
|---|---|
| An attendee gets another attendee’s private RSVP | Does the server check access to that specific record? |
| An unauthorized person views the organizer attendee list | Are organizer access rules and account recovery appropriate? |

**Scope:** sign-in, RSVP creation, and organizer attendee lists in staging. Exclude production and the email provider’s internal security unless separately authorized.

???
The app has attendees, organizers, browsers, a web application, and a database. Sign-in alone does not grant permission to every record: the server must enforce the access rule. These are plausible scenarios to investigate, not claims that the application has confirmed vulnerabilities.

---

<!-- layout: statement -->
# Use scores as a sorting aid

The 1–3 ratings below are illustrative team judgments, not calibrated probabilities or universal defaults.

```bash
python3 - <<'PY'
threats = [
    ("T1", 3, 3, "Attendee reads another attendee's private RSVP"),
    ("T2", 2, 3, "Unauthorized person views the organizer attendee list"),
]
for threat_id, likelihood, impact, scenario in threats:
    score = likelihood * impact
    print(f"{threat_id}: {likelihood} x {impact} = {score} - {scenario}")
PY


```
???
The example multiplies team-assigned likelihood and impact ratings to help explain a priority. A score of 9 does not mean a scenario is exactly 1.5 times riskier than one scored 6. Record the reasoning and uncertainty behind the ratings.

---

<!-- layout: statement -->
# Test only with clear permission

- Get approval from the system owner and confirm written scope: target, environment, accounts, methods, and dates.
- Prefer staging or a local environment with synthetic accounts and data.
- Set stop conditions; avoid real-user records, disruption, or out-of-scope systems.
- Stop and use the agreed reporting route if sensitive data or unexpected effects appear.
- Record what you did, what you did not test, and the environment.

???
Technical access, a public website, or curiosity does not grant permission to test. For the RSVP scenario, use two synthetic staging accounts and check the expected access rule without viewing real attendees’ information. If a test would exceed the approved scope or risk real data or service, stop.

---

<!-- layout: statement -->
# Trade-offs and common mistakes

| Prefer | Avoid |
|---|---|
| A small, current model with stated assumptions and exclusions | A large document no one maintains |
| Explaining impact, likelihood, and uncertainty | Treating a subjective score as objective truth |
| Checking server-side permission for each action and record | Assuming sign-in means authorization |
| Starting from assets and application behavior | Starting with tools, attack names, or unverified claims |

A threat model guides secure implementation, review, monitoring, and response; it does not replace them.

???
Simple models are easier to maintain but can omit details, so ask system operators to review assumptions and exclusions. Diagrams and priorities can become stale after role changes, new data flows, APIs, or integrations. Keep the model useful by revisiting it as the system changes.

---

<!-- layout: statement -->
# Practise: make a one-page model

Choose a class forum or personal task manager. Spend 20 minutes:

1. State purpose, scope, and exclusions.
2. List three assets and at least two user roles.
3. Draw components and trust boundaries.
4. Write two actor–action–consequence scenarios.
5. Name a safeguard and safe authorized verification for each.
6. Record an assumption to confirm with the owner.

???
Ask a partner whether they can identify what the app protects, which checks happen on the server, and which tests are permitted. If not, clarify the model before adding more jargon. Keep each proposed test within explicit authorization.

---

<!-- layout: recap -->
# Model first. Test within scope.

- **Assets** matter; **threats** may cause harm; **vulnerabilities** may enable it; **risk** depends on context.
- Map the attack surface, data flows, and trust boundaries.
- Turn plausible scenarios into safeguards and authorized tests.
- Record assumptions, exclusions, results, and owners; revisit the model as the system changes.

???
A lightweight threat model makes security questions actionable without pretending to predict every attack. Use it to guide decisions, and test only with clear permission, an agreed scope, and safe stop conditions.
