---
title: "Security Foundations: Model Risk Before You Build"
slug: "01-security-foundations"
number: 1
module: "security-foundations"
summary: "Learn to identify security-relevant assets, map trust boundaries, make a lightweight threat model, and test only with clear permission."
objectives:
  - "Distinguish assets, threats, vulnerabilities, and risks."
  - "Identify trust boundaries and an application's attack surface."
  - "Create a small, actionable threat model."
  - "Plan security testing within explicit legal and ethical limits."
prerequisites: []
estimatedMinutes: 35
status: "draft"
sources:
  - title: "OWASP Application Security Verification Standard"
    url: "https://owasp.org/www-project-application-security-verification-standard/"
  - title: "OWASP Web Security Testing Guide"
    url: "https://owasp.org/www-project-web-security-testing-guide/"
  - title: "OWASP Cheat Sheet Series"
    url: "https://cheatsheetseries.owasp.org/"
---


## Why this matters

Your team is preparing to launch a small events website. Attendees can RSVP, and organizers can view attendee lists. During review, someone asks: “Can one attendee see another person’s private RSVP?” No one knows. The feature works, the page looks right, and the team has not written down who should be allowed to see what.

This is a security problem before it is a coding problem. The application handles personal information, has different kinds of users, and crosses boundaries between a browser, a web service, a database, and possibly an email provider. If the team cannot describe those elements, it is difficult to choose useful controls or tests.

Security foundations give you a practical way to ask better questions early. You do not need a large report or a perfect prediction of every attack. You need a clear picture of what matters, where trust changes, what could go wrong, and what you are permitted to test.

## Mental model

A lightweight threat model is a structured conversation about a system. Start with what the system does and what needs protection. Map the main data flows and boundaries. Then ask how those flows could be misused, what weaknesses would make misuse possible, and which safeguards or tests would reduce the risk.

Keep four terms separate:

- **Asset:** Something valuable that needs protection. It may be data, an account, a service, or the ability to keep operating.
- **Threat:** A possible cause of harm, such as an unauthorized person trying to view private information.
- **Vulnerability:** A weakness that could let a threat cause harm, such as a missing authorization check.
- **Risk:** The chance and consequences of harm in a particular context.

A threat model is not a guarantee that an application is secure. It is a way to make assumptions visible and turn vague concerns into decisions the team can revisit.

## Assets, threats, vulnerabilities, and risk

Begin with assets, not attack techniques. Ask what the application stores, processes, or depends on. Information can be sensitive even when it is not a password or payment card. A person’s attendance at an event may reveal a private association or a schedule.

Next, describe threats in terms of an actor, an action, and a possible consequence. “Bad input” is not a useful threat statement. “A visitor submits content that is displayed to other visitors and exposes their accounts” is more specific, even before you decide whether a vulnerability exists.

| Concept | Events app example | Useful question |
|---|---|---|
| Asset | Private RSVP records | What could harm a user or the business if exposed? |
| Threat | An attendee views someone else’s RSVP | Who might cause harm, intentionally or accidentally? |
| Vulnerability | The server checks sign-in but not access to that specific RSVP | What weakness could make the scenario possible? |
| Risk | Exposure of attendance information, with consequences for affected people | How plausible is the scenario, and how serious is the harm? |

Risk is contextual. Teams sometimes use likelihood and impact to help compare scenarios, but no single score is a universal measurement of security. NIST SP 800-30 describes risk assessment as a process that considers threats, vulnerabilities, likelihood, and impact. For a small team, a transparent qualitative rating can be enough to decide what to investigate first. Record why you chose it, who owns the decision, and what evidence would change it.

Do not confuse a long list of hypothetical threats with a useful model. Prioritize scenarios that could affect important assets through real application features, integrations, or operating practices.

## Trust boundaries and attack surfaces

A **trust boundary** is a point where data, authority, or assumptions move between components or parties with different levels of trust. A browser is controlled by its user. A server should not assume a browser’s claims are true just because the normal interface produced them. A database may be operated by your organization but still needs controls against misuse and accidental exposure.

The **attack surface** is the set of places where an actor can interact with the system or influence it. For a web application, this can include pages, API endpoints, file uploads, sign-in and recovery flows, administrative tools, and third-party integrations. Inventory the surfaces that exist; do not assume that a feature is harmless because it is rarely used.

```mermaid
flowchart LR
    Visitor["Visitor's browser"] -->|"HTTP request"| Web["Events web app"]
    Organizer["Organizer's browser"] -->|"HTTP request"| Web
    Web -->|"Queries"| DB[("RSVP database")]
    Web -->|"Notification request"| Email["Email provider"]
    subgraph Organization["Organization-controlled services"]
        Web
        DB
    end
```

The diagram is a starting point, not a claim that every deployment has this exact shape. For example, the email provider is outside the organization’s direct control, and the browser is outside the application’s control. Those differences affect what you can trust and what you need to verify.

A boundary does not mean a component is automatically unsafe. It means the team should state what crosses it and what checks apply. For instance, the server should determine whether the signed-in user may view a particular RSVP; it should not rely on a user-supplied identifier as proof of permission.

```json
{
  "frames": [
    {
      "title": "Request begins",
      "description": "A browser sends a request across the public network."
    },
    {
      "title": "Server checks",
      "description": "The application validates the request and checks the user's authority."
    },
    {
      "title": "Data access",
      "description": "Only permitted data is returned across the boundary."
    }
  ]
}
```

## Threat modelling a small application

A useful first model can fit on a page. State the system’s purpose and scope, name its users and important assets, and draw its main components and data flows. Mark trust boundaries. Then write a short set of plausible threat scenarios and decide what to do about them.

A structured prompt such as STRIDE can help teams remember categories of concern: spoofing, tampering, repudiation, information disclosure, denial of service, and elevation of privilege. Treat it as a prompt, not a checklist that proves completeness. A category may be irrelevant to a particular feature, while a risk that matters to users may not fit neatly into one label.

For each scenario, record the affected asset, likely weakness, impact, existing safeguards, and a next action. Actions should be testable: “add security” is vague; “verify that the server checks event ownership before returning the attendee list” is actionable. Identify an owner and revisit the model when the design changes.

```mermaid
flowchart TD
    A["Describe purpose and scope"] --> B["List assets and actors"]
    B --> C["Map components, data flows, and boundaries"]
    C --> D["Write plausible threat scenarios"]
    D --> E["Choose safeguards and authorized tests"]
    E --> F["Record owner, evidence, and open questions"]
    F -->|"Design or deployment changes"| A
```

Threat modelling works best as a repeatable design activity. A short review while a feature is being planned can reveal a missing authorization rule. The same review after a new integration or a different data-retention policy may find a different set of concerns.

## Ethics, permission, and safe testing

Security work must be authorized. Having technical access, finding a public website, or being curious about a weakness does not grant permission to test it. Before any test, get clear approval from the system owner and confirm the written scope: which system, environment, accounts, dates, methods, and data are allowed.

Prefer a local or dedicated staging environment with synthetic accounts and data. Keep tests limited to the question you need to answer. Avoid accessing real users’ records, changing or deleting data, disrupting service, or testing neighboring systems that are not explicitly in scope. If you encounter unexpected sensitive information or an unexpected service effect, stop and follow the agreed reporting route.

A safe test plan includes stop conditions and a way to report results. For example, stop if a test would require viewing another real person’s record, affects a shared environment, or goes beyond the approved time window. NIST SP 800-115 offers guidance on planning and conducting technical security testing; its central lesson for this work is that testing needs authorization, scope, and careful handling of findings.

Responsible testing also means documenting what you did and did not test. A finding from a staging environment is evidence about that environment and configuration; it is not proof that every production path has the same behavior.

## Worked example

Use the events app from the opening problem. Assume it has three components: browsers, a web application, and a database. Attendees can create accounts and RSVP. Organizers can manage events and view attendee lists. The team owns a staging environment and can create synthetic accounts. The model does not assume a specific cloud provider, authentication method, or database product.

**Step 1: Set scope.** Include sign-in, RSVP creation, and the organizer attendee-list feature. Exclude the email provider’s internal security and the production environment because the team has not authorized testing there. Note those exclusions rather than silently treating them as covered.

**Step 2: Name assets and actors.** Assets include account credentials, RSVP records, event details, and the availability of the service. Actors include attendees, organizers, application operators, and people who are not signed in. An actor is a role in the model, not an accusation about a particular person.

**Step 3: Map data and authority.** A browser sends an event request to the application. The application reads or updates records in the database. Organizers have more authority than attendees, and an attendee should only have access to their own private RSVP information. The server, not the browser, must enforce that distinction.

**Step 4: Write scenarios.** Two plausible scenarios are: an attendee receives another attendee’s private RSVP because the server does not verify access to that record; and an unauthorized person gains access to an organizer account and views the attendee list. These are scenarios, not claims that the app has those weaknesses.

**Step 5: Rank for discussion.** For this example only, use a team-defined 1–3 scale, where 1 means lower and 3 means higher. The team assigns the first scenario likelihood 3 and impact 3 because the list contains personal information and the feature serves many events. It assigns the second likelihood 2 and impact 3. Multiplying the ratings gives a simple sorting aid, not a calibrated probability or a standard security score.

This short Python 3 command demonstrates that arithmetic. The values are illustrative judgments, not recommended defaults:

```sh
python3 - <<'PY'
threats = [
    {
        "id": "T1",
        "likelihood": 3,
        "impact": 3,
        "scenario": "Attendee reads another attendee's private RSVP",
    },
    {
        "id": "T2",
        "likelihood": 2,
        "impact": 3,
        "scenario": "Unauthorized person views the organizer attendee list",
    },
]

for threat in threats:
    score = threat["likelihood"] * threat["impact"]
    print(
        f'{threat["id"]}: {threat["likelihood"]} x '
        f'{threat["impact"]} = {score} - {threat["scenario"]}'
    )
PY
```

Expected output:

```text
T1: 3 x 3 = 9 - Attendee reads another attendee's private RSVP
T2: 2 x 3 = 6 - Unauthorized person views the organizer attendee list
```

The scores do not prove T1 is exactly 1.5 times riskier than T2. They help the team explain why it chooses to address T1 first. If the ratings are uncertain, record the uncertainty and gather evidence rather than presenting the score as fact.

**Step 6: Choose safeguards and a safe test.** For T1, require a server-side authorization check before returning RSVP details. In staging, create two synthetic attendee accounts and verify that each account can access only its own private information. For T2, review the organizer access rules and account recovery process, then test the permitted flows with a synthetic organizer account. Do not attempt these checks against production or real attendee accounts without explicit authorization.

**Step 7: Record the result.** Capture the environment, test accounts, expected and actual outcomes, and any limitations. If the test finds a problem, document the affected feature and report it through the agreed channel. Retest the fix in scope. Keep the threat model current if the team changes roles, data flows, or integrations.

```json
{
  "frames": [
    {
      "title": "Model the scenario",
      "description": "An attendee requests private RSVP information."
    },
    {
      "title": "Check authority",
      "description": "The server verifies that this attendee may access the requested record."
    },
    {
      "title": "Test safely",
      "description": "Two synthetic staging accounts confirm the intended access rule."
    }
  ]
}
```

## Trade-offs and failure modes

A small model is easier to maintain than a large document no one uses. Its limitation is that it may omit details, especially in complex deployments. Reduce that risk by naming assumptions, exclusions, and open questions; ask the people who operate the system to review them.

Risk scoring can make priorities easier to discuss, but subjective numbers can create false precision. Use the reasoning behind a score, not just the number. Some teams may instead sort by impact, legal or contractual obligations, exposure, or the ease of reducing the risk. Choose a method the team can explain and apply consistently.

Likewise, a diagram can become stale. Treat it as a living design aid and revisit it after significant changes: a new API, a new data type, a role change, or a third-party integration. A threat model cannot replace secure implementation, code review, operational monitoring, or incident response. It helps direct those activities; it does not guarantee their outcome.

## Common mistakes

- **Starting with tools or attack names.** Start with assets and application behavior so testing has a purpose.
- **Treating every user as equally trusted.** Roles differ, and trust can change at a boundary.
- **Assuming sign-in means authorization.** A known user still needs permission for the particular action and record.
- **Calling a hypothetical weakness a confirmed vulnerability.** Label assumptions and verify only within authorized scope.
- **Treating a score as objective truth.** Explain the scale, reasoning, and uncertainty.
- **Testing without a defined boundary.** Confirm the target, environment, method, time window, and stop conditions first.
- **Leaving out exclusions.** A reader needs to know what the model does not cover.

## In an interview

**How would you threat-model a small web application?** Explain that you would clarify purpose and scope, identify users and valuable data, map components and trust boundaries, write plausible threat scenarios, and select prioritized safeguards and authorized tests. Mention that you would record assumptions and revisit the model when the design changes.

**What is the difference between a threat and a vulnerability?** A threat is a possible cause of harm; a vulnerability is a weakness that may let that harm occur. A risk describes the likelihood and consequences in context.

**How do you approach testing a suspected access-control issue?** State that you would get written authorization, use the approved environment and synthetic accounts, confirm the expected access rule, stop if the test risks real data or service disruption, and document the outcome. Be clear that discovering a possible issue does not itself authorize broader testing.

## Practice

Choose a small application you know, such as a class forum or a personal task manager. Spend 20 minutes writing a one-page model:

1. State the purpose and what is in and out of scope.
2. List three assets and at least two user roles.
3. Draw the main components and mark trust boundaries.
4. Write two threat scenarios using an actor, action, and possible consequence.
5. For each, name one safeguard and one safe, authorized way to verify it.
6. Record one assumption that you would ask the system owner to confirm.

Review your work with a partner. Can they tell what the app protects, which checks happen at the server, and which tests are permitted? If not, make the model clearer rather than adding more jargon.

## Recap

Security foundations begin with understanding the system and what matters to its users. Assets, threats, vulnerabilities, and risks are related but distinct. Trust boundaries highlight where data or authority changes hands, while the attack surface describes where interaction is possible. A lightweight threat model turns those ideas into safeguards and scoped tests. Always make assumptions visible and test only with permission.

## Further reading

- [NIST SP 800-30 Rev. 1: Guide for Conducting Risk Assessments](https://csrc.nist.gov/pubs/sp/800/30/r1/final) — guidance on risk assessment concepts and process.
- [OWASP Threat Modeling Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Threat_Modeling_Cheat_Sheet.html) — practical prompts for building and maintaining threat models.
- [NIST SP 800-115: Technical Guide to Information Security Testing and Assessment](https://csrc.nist.gov/pubs/sp/800/115/final) — planning and conducting authorized security assessments.
- [NIST Cybersecurity Framework 2.0](https://www.nist.gov/cyberframework) — a framework for organizing cybersecurity risk management activities.
