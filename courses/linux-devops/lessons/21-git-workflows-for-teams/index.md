---
title: "Git workflows for teams"
slug: "21-git-workflows-for-teams"
number: 21
module: "automation"
summary: "Branching models, pull requests, reviews, protected branches and release tags with semantic versioning."
objectives:
  - "Choose between trunk-based development and GitFlow for a given team"
  - "Run a pull request workflow with required checks and reviews"
  - "Tag and version releases with semantic versioning"
prerequisites: []
estimatedMinutes: 35
status: "review"
sources:
  - title: "Semantic Versioning 2.0.0"
    url: "https://semver.org/"
  - title: "GitHub Docs: About protected branches"
    url: "https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches"
  - title: "GitHub Docs: About pull requests"
    url: "https://docs.github.com/en/pull-requests"
  - title: "Pro Git book: Branching workflows"
    url: "https://git-scm.com/book/en/v2/Git-Branching-Branching-Workflows"
  - title: "Trunk Based Development"
    url: "https://trunkbaseddevelopment.com/"
---

## Why this matters

A team of six developers works on one web app. Each person starts a feature branch on Monday and merges it on Friday. That is six branches, each about five days old, each touching some of the same files.

On Friday afternoon the first merge goes in cleanly. The second hits conflicts in two files. By the sixth merge, the branch is based on code that has changed in 40 places since Monday. The developer spends three hours resolving conflicts and then finds that the tests fail. Nobody knows which of the six merges broke them. The release slips to Tuesday.

The problem is not Git. The problem is that the team never agreed on how work flows into the shared branch: how long a branch may live, who has to look at it, which checks must pass, and how a release gets a name. This lesson gives you those agreements. You will pick a branching model, set up a pull request workflow that the platform enforces, and name releases so that users of your software know what changed.

## Mental model

Think of the main branch as a shared road that must stay open. Every change is a short detour: you leave the road, do your work, and rejoin it through a gate. The gate checks that your change builds, passes tests and has been read by a second person. If the gate is strict and the detours are short, the road never closes.

```mermaid
flowchart LR
    M1["main"] --> B["short branch"]
    B --> C["commits"]
    C --> PR["pull request"]
    PR --> G{"checks pass and review approved?"}
    G -->|"yes"| M2["main, updated"]
    G -->|"no"| C
    M2 --> T["tag v1.4.0"]
```

Notice the loop back from the gate to the commits. A failing check or a review comment does not reach main. You fix the branch and try the gate again. The tag at the end is a fixed name for one exact commit that you shipped.

Every workflow in this lesson is a variation on this picture. They differ in how many roads there are, how long the detours last, and where the gates sit.

## Branching models

A branching model is the team's rule for which branches exist and how changes move between them. Two models cover most teams.

### Trunk-based development

In trunk-based development there is one long-lived branch, usually called `main` (the "trunk"). Developers create short branches that live hours to a day or two, then merge back through a pull request. Some very small teams commit straight to main, but most use short pull requests.

The rules are simple:

- Branches are short. A common target is merging within one working day.
- Main is always releasable. If main is broken, fixing it is the top priority.
- Unfinished features are merged but hidden behind a **feature flag**, a runtime switch that turns code on or off without a new deploy. Lesson 23 covers flags in depth.
- Releases are cut from main, either on every merge (continuous deployment) or by tagging a commit on main.

Because branches are small and short, conflicts are small too. A branch that is one day old has seen a day of other people's changes, not a week.

### GitFlow

GitFlow, described by Vincent Driessen in 2010, uses several long-lived branches:

- `main` holds only released code. Every commit on main is a release and gets a tag.
- `develop` is where finished features collect between releases.
- `feature/*` branches start from develop and merge back into develop.
- `release/*` branches start from develop when a release is being prepared. Only fixes go in. They merge into both main and develop.
- `hotfix/*` branches start from main to fix production urgently, then merge into both main and develop.

```mermaid
flowchart LR
    F["feature branch"] --> D["develop"]
    D --> R["release branch"]
    R --> M["main, tagged"]
    R --> D
    M --> H["hotfix branch"]
    H --> M
    H --> D
```

Notice that release and hotfix branches merge into two places. That double merge is where GitFlow gets its safety for versioned products, and also where it gets its cost: every fix must land in two branches, and forgetting one means the bug comes back in the next release.

GitFlow fits software that ships numbered versions on a schedule and supports several of them at once, such as a desktop app, a library or firmware. It fits poorly with a web service that deploys many times a day, because there is only ever one version in production. Driessen himself later added a note to the original post saying that teams doing continuous delivery should consider a simpler flow.

### Choosing

| Question | Trunk-based | GitFlow |
|---|---|---|
| How many versions run in production? | One | Several, each supported |
| How often do you release? | Daily or more | Weeks to months |
| Where does unfinished work live? | On main, behind a flag | On a feature branch or develop |
| Typical branch age | Hours to 2 days | Days to weeks |
| Merge conflicts | Small and frequent | Larger and rarer |
| Needs strong CI? | Yes, main must stay green | Helps, but release branches add a buffer |

A middle path is common: trunk-based development plus a short-lived release branch cut from main when you need to stabilise a version, for example a mobile app waiting for store review. Fixes land on main first and are cherry-picked to the release branch.

## Pull requests and reviews

A pull request (GitLab calls it a merge request) is a proposal to merge one branch into another. It bundles the diff, the discussion, the review decision and the CI results in one place. It is the gate from the mental model.

### A pull request, step by step

```anim
{
  "type": "graph",
  "title": "One change through the pull request gate",
  "nodes": [
    { "id": "dev", "label": "Developer", "col": 0, "row": 1 },
    { "id": "br", "label": "Branch", "col": 1, "row": 1 },
    { "id": "pr", "label": "Pull request", "col": 2, "row": 1 },
    { "id": "ci", "label": "CI checks", "col": 3, "row": 0 },
    { "id": "rv", "label": "Reviewer", "col": 3, "row": 2 },
    { "id": "main", "label": "main", "col": 4, "row": 1 },
    { "id": "tag", "label": "Tag v1.4.0", "col": 5, "row": 1 }
  ],
  "edges": [
    { "from": "dev", "to": "br", "label": "push" },
    { "from": "br", "to": "pr", "label": "open" },
    { "from": "pr", "to": "ci" },
    { "from": "pr", "to": "rv" },
    { "from": "ci", "to": "main" },
    { "from": "rv", "to": "main" },
    { "from": "main", "to": "tag" }
  ],
  "frames": [
    { "active": ["dev", "br"], "edges": [["dev", "br"]], "caption": "The developer pushes a short branch with a few commits." },
    { "active": ["br", "pr"], "edges": [["br", "pr"]], "caption": "Opening a pull request starts the gate." },
    { "active": ["pr", "ci"], "edges": [["pr", "ci"]], "status": { "ci": "failed" }, "caption": "CI runs the tests and one fails, so merging is blocked." },
    { "active": ["pr", "ci", "rv"], "edges": [["pr", "ci"], ["pr", "rv"]], "status": { "ci": "passed", "rv": "approved" }, "caption": "A fix commit turns CI green and a reviewer approves." },
    { "active": ["main"], "edges": [["ci", "main"], ["rv", "main"]], "status": { "main": "merged" }, "caption": "Both conditions hold, so the change merges into main." },
    { "active": ["main", "tag"], "edges": [["main", "tag"]], "caption": "Later, a release tag names the exact commit that shipped." }
  ]
}
```

Notice that CI and review are separate conditions and both must hold. A green build does not replace a human reading the change, and an approval does not replace the tests.

### Keep pull requests small

Small pull requests get better reviews. A reviewer can hold 100 to 300 changed lines in their head and spot a real bug. At 2,000 lines, most reviewers skim. These numbers are a rule of thumb, not a measurement, but almost every team that tracks review quality finds the same shape.

Ways to keep them small:

- Split refactoring from behaviour change. One pull request renames a function across 30 files; the next changes what it does.
- Merge incomplete features behind a flag instead of waiting until the whole feature is done.
- Stack pull requests: the second branch starts from the first, and each is reviewed separately.

### What a reviewer checks

A good review asks: does this do what the description says, is it correct at the edges (empty input, errors, concurrency), is it tested, and will the next person understand it? Formatting and lint rules should be checked by CI, not by people. Every comment a machine could have made wastes a human's attention.

A **CODEOWNERS** file maps paths to the people or teams who must review changes to them. On GitHub it lives in `.github/`, the repository root or `docs/`. A line such as `/infra/ @org/platform-team` means any change under `infra/` requests a review from that team, and branch protection can make their approval required.

### Merge methods

When a pull request merges, the platform can combine its commits in three ways:

- **Merge commit:** keeps every commit and adds a merge commit with two parents. History shows exactly what happened, including messy work-in-progress commits.
- **Squash merge:** turns the whole pull request into one commit on main. History on main is one commit per change, which makes `git revert` of a whole change easy.
- **Rebase merge:** replays each commit on top of main with no merge commit. History is linear but keeps the individual commits.

Many trunk-based teams use squash merges so that each commit on main is one reviewed, tested change. Whatever you pick, pick one and enforce it in the repository settings.

### Keeping your branch current

Before merging, your branch should include the latest main, so CI tests the code as it will look after the merge. Two ways:

```bash
git fetch origin
git rebase origin/main          # replay your commits on top of the latest main
git push --force-with-lease     # update the remote branch safely
```

`--force-with-lease` refuses to overwrite the remote branch if someone else pushed to it since you last fetched, which plain `--force` does not check. Only rebase branches that you alone work on. If others share the branch, use `git merge origin/main` instead.

## Protected branches

Agreements that rely on memory fail at 6 p.m. on a Friday. A **protected branch** turns the agreement into a rule the server enforces. On GitHub you set this with branch protection rules or with rulesets; GitLab and other platforms have equivalent settings.

Common rules for main:

- **Require a pull request before merging.** No direct pushes, not even from admins if you also disable bypass.
- **Require approvals**, for example one or two, and optionally from code owners.
- **Dismiss stale approvals** when new commits are pushed, so an approval covers the code that actually merges.
- **Require status checks to pass**, naming the exact CI jobs. Optionally require the branch to be up to date with main first.
- **Block force pushes and deletion** of the branch.
- **Require linear history** if you use squash or rebase merges.

The life of a pull request under these rules looks like this:

```mermaid
stateDiagram-v2
    [*] --> Open
    Open --> ChecksRunning: push commits
    ChecksRunning --> ChangesNeeded: check fails or review requests changes
    ChangesNeeded --> ChecksRunning: push fix
    ChecksRunning --> Approved: checks pass and approval given
    Approved --> ChecksRunning: new commit dismisses approval
    Approved --> Merged: merge
    Merged --> [*]
```

Notice the edge from Approved back to ChecksRunning. Without "dismiss stale approvals", someone could get approval for a tiny change and then push a large one.

### The "up to date" problem and merge queues

Requiring branches to be up to date has a cost. If ten pull requests are ready at once, each merge makes the other nine out of date. Each must update, rerun CI and race again. With a 15-minute CI run, the tenth author can wait more than two hours.

A **merge queue** solves this. Approved pull requests join a queue. The platform builds a temporary branch of main plus the queued changes in order, runs CI on that combination, and merges each one only if its combined build passes. GitHub, GitLab and several third-party tools offer this. You keep the guarantee that main was tested as merged, without the manual race.

## Release tags and semantic versioning

A release needs a stable name that points at exactly one commit. A **tag** is that name. Use annotated tags for releases, because they store the tagger, date and a message, and can be signed:

```bash
git tag -a v1.4.0 -m "Release 1.4.0: CSV export and faster search"
git push origin v1.4.0
git describe --tags      # on a later commit, prints e.g. v1.4.0-3-g9fceb02
```

The `git describe` output means "three commits after v1.4.0, at commit 9fceb02". It is a handy build identifier.

### Semantic versioning

**Semantic versioning** (SemVer) gives a version number meaning. The format is `MAJOR.MINOR.PATCH`, and the rules from semver.org are:

- Increment **MAJOR** when you make an incompatible change to the public API.
- Increment **MINOR** when you add functionality in a backward-compatible way.
- Increment **PATCH** when you make backward-compatible bug fixes.
- When you increment one number, reset the numbers to its right to zero.
- A **pre-release** adds a hyphen and identifiers, such as `2.0.0-rc.1`. It sorts before `2.0.0`.
- **Build metadata** adds a plus sign, such as `1.4.0+build.512`. It is ignored when comparing versions.
- Major version zero (`0.y.z`) is for initial development. Anything may change at any time.

SemVer only works if you have declared a **public API**: the functions, endpoints, flags or file formats that users rely on. Without that, nobody can say whether a change is "breaking".

```anim
{
  "type": "table",
  "title": "Choosing the next version",
  "columns": ["Change", "Kind", "Version"],
  "frames": [
    { "rows": [["Starting release", "-", "1.3.2"]], "highlight": [[0, 2]], "caption": "The current release is 1.3.2." },
    { "rows": [["Starting release", "-", "1.3.2"], ["Fix CSV quoting bug", "fix", "1.3.3"]], "highlight": [[1, 2]], "caption": "A backward-compatible fix bumps PATCH." },
    { "rows": [["Starting release", "-", "1.3.2"], ["Fix CSV quoting bug", "fix", "1.3.3"], ["Add JSON export", "feature", "1.4.0"]], "highlight": [[2, 2]], "caption": "A new compatible feature bumps MINOR and resets PATCH to 0." },
    { "rows": [["Starting release", "-", "1.3.2"], ["Fix CSV quoting bug", "fix", "1.3.3"], ["Add JSON export", "feature", "1.4.0"], ["Rename --out flag", "breaking", "2.0.0"]], "highlight": [[3, 2]], "caption": "Renaming a public flag breaks users, so MAJOR goes up." },
    { "rows": [["Starting release", "-", "1.3.2"], ["Fix CSV quoting bug", "fix", "1.3.3"], ["Add JSON export", "feature", "1.4.0"], ["Rename --out flag", "breaking", "2.0.0"], ["Test the 2.1 build", "pre-release", "2.1.0-rc.1"]], "highlight": [[4, 2]], "caption": "A release candidate gets a pre-release suffix and sorts before 2.1.0." }
  ]
}
```

Notice that the kind of change, not its size, sets the bump. A one-line rename of a public flag is a major release; a 2,000-line internal rewrite with the same behaviour is a patch.

### Automating version bumps

Some teams write commit messages in a structured form, such as the Conventional Commits style (`fix: ...`, `feat: ...`, `feat!: ...` for breaking changes). A release tool then reads the commits since the last tag, picks the bump and writes the changelog. This works well when every merge to main is a squash commit with a checked message title.

A web service with no external API consumers often does not need SemVer at all. Tagging each deploy with the date or the commit SHA is enough. SemVer pays off when other people install or call your software and need to know whether an upgrade is safe.

## Worked example

A team of 6 developers runs a web service and a small client library that partners install. Today they use GitFlow. Illustrative numbers from their last quarter:

- Average feature branch age at merge: 6 working days.
- Releases: one every 2 weeks, from a release branch.
- Time spent resolving conflicts: about 3 hours per developer per release.
- Two hotfixes last quarter were merged into main but forgotten in develop, so the bugs came back.

They decide to move the web service to trunk-based development and keep SemVer for the library.

**Step 1: set the branch rules.** They protect main: pull request required, 1 approval, stale approvals dismissed, status checks `lint` and `test` required, force pushes blocked, squash merges only. They delete `develop` after merging it into main one last time.

**Step 2: shrink the branches.** The target is merging within 1 day. A feature that takes 5 days becomes 4 or 5 pull requests: a schema migration, a backend endpoint behind a flag, two UI pieces behind the same flag, then a final pull request that turns the flag on.

**Step 3: estimate the conflict cost.** Conflicts grow with how much main changes while a branch is open. Assume the team merges about 12 pull requests per day once branches are small. A one-day branch sees about 12 other merges. A six-day branch used to see about 6 days × 4 merges per day = 24 large merges. The new branches see half as many merges, and each merge is a fraction of the size, so conflicts become rare and small. The team expects conflict time to drop from 3 hours per release to a few minutes per day. These are planning estimates; they agree to measure after a month.

**Step 4: handle CI contention.** 12 merges a day with a 15-minute CI run and "require up to date" would cause rebase races around lunch and late afternoon. They turn on a merge queue so that main is always tested as merged without anyone babysitting a branch.

**Step 5: version the library.** The library keeps SemVer. Its current version is 3.2.1. This month's changes are: a timeout bug fix, a new optional `retries` parameter, and nothing else. The fix alone would be 3.2.2; the new parameter is a compatible feature, so the release is **3.3.0**. Next quarter they plan to remove a deprecated function. That is a breaking change, so it waits for **4.0.0**, with `4.0.0-rc.1` published first for partners to test.

**Step 6: tag deploys of the service.** The service deploys on each merge, so it does not need SemVer. CI tags each deployed image with the commit SHA, and a weekly annotated tag such as `service-2026-w48` marks a known-good point for rollback.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Trunk-based | Small conflicts, fast feedback, always releasable main | Needs fast, reliable CI and feature flags | One production version, frequent releases |
| GitFlow | Clear release staging, parallel supported versions | Double merges, long branches, slower feedback | Versioned products with scheduled releases |
| Release branch from main | Stabilise one version without freezing main | Cherry-picks to maintain | App store or customer-installed releases |
| Squash merge | One reviewed change per commit, easy revert | Loses intermediate commits | Most application repos |
| Merge queue | Main tested as merged, no rebase races | Extra CI runs, some queue delay | Busy repos with required up-to-date checks |
| SemVer | Users know if an upgrade is safe | Needs a declared public API and discipline | Libraries, APIs and tools others install |

Failure modes to watch:

- **Broken main.** Under trunk-based development, a red main blocks everyone. Treat it as an incident: revert first, then fix.
- **Flag debt.** Flags that are never removed pile up and create untested code paths. Give each flag an owner and a removal date.
- **Forgotten back-merge.** In GitFlow, a hotfix that lands on main but not develop reappears in the next release.
- **Bypassed protection.** Admin bypass, used "just this once", ships an untested change. Log and review every bypass.
- **Version lies.** A breaking change shipped as a minor release breaks users who trusted the number. Once released, a version's contents must never change; publish a new version instead.

## Common mistakes

- **Long-lived feature branches:** they turn merging into a project of its own. Merge small pieces daily and hide unfinished work behind flags.
- **Requiring reviews but not checks:** reviewers approve code that does not build. Require named CI jobs as status checks.
- **Reviewing style by hand:** humans spend attention on spacing instead of logic. Put formatting and lint in CI.
- **Moving or reusing a release tag:** anyone who already fetched it now has a different commit under the same name. Never move a published tag; cut a new version.
- **Using `git push --force` on a shared branch:** it can silently delete a teammate's commits. Use `--force-with-lease`, and only on your own branches.
- **Calling every change a patch:** users upgrade expecting safety and get breakage. Decide the bump from the public API impact.

## In an interview

This comes up as "How does your team get code into production?" or "How would you set up a repo for a new team of eight?"

A strong answer names a branching model and justifies it by release frequency and the number of supported versions. It describes the gate: pull requests, required CI checks, at least one approval, stale approvals dismissed, no force pushes to main. It mentions small pull requests, feature flags for unfinished work, and how releases are named, with SemVer for anything others depend on.

Likely follow-ups:

- **"Why not GitFlow everywhere?"** GitFlow's release and develop branches help when several versions are supported. For one continuously deployed service they add double merges and delay without adding safety.
- **"Ten approved pull requests are waiting and each rebase reruns CI. What do you do?"** Use a merge queue, which tests main plus queued changes together and merges in order.
- **"Is removing a deprecated endpoint a minor release?"** No. Removing anything from the public API is incompatible, so it is a major release, ideally after a deprecation period.

## Practice

1. A command-line tool is at version 2.7.4. The next release fixes two bugs, adds a new `--json` flag, and changes the default output from plain text to colour when writing to a terminal. Scripts that parse the plain output may break. What version should it be?

> [!TIP]
> **Answer:** 3.0.0. The fixes alone would give 2.7.5 and the new flag 2.8.0, but changing default output that scripts depend on is incompatible with the public interface, so MAJOR goes up and MINOR and PATCH reset to zero. A gentler path is to ship 2.8.0 with colour opt-in, then switch the default in 3.0.0.

2. Your team protects main with one required approval and required status checks, but last week a developer got approval for a two-line change and then pushed 400 more lines before merging. Which rule was missing, and what else would you add?

> [!TIP]
> **Answer:** "Dismiss stale pull request approvals when new commits are pushed" was missing, so the old approval still counted. Also consider requiring the approval of the most recent push by someone other than its author, and CODEOWNERS review for sensitive paths.

3. A mobile team releases to an app store every two weeks, and review takes up to three days. They want trunk-based development. How do they stop new work on main from entering a release under review?

> [!TIP]
> **Answer:** Cut a short-lived release branch from main when the release is frozen, build the store submission from it, and land any fix on main first, then cherry-pick it to the release branch. Main stays open, and the release branch is deleted after the release is final.

## Recap

- A branching model is a team agreement about which branches exist and how changes flow between them.
- Trunk-based development keeps one releasable main and short branches; it needs good CI and feature flags.
- GitFlow adds develop, release and hotfix branches; it suits products with several supported versions.
- Pull requests combine CI results and human review; keep them small so reviews catch real bugs.
- Protected branches make the rules enforceable: required checks, approvals, dismissed stale approvals, no force pushes.
- Merge queues keep main tested as merged when many changes are ready at once.
- Annotated tags name releases; SemVer encodes compatibility as MAJOR.MINOR.PATCH, decided by public API impact.

## Further reading

- [Semantic Versioning 2.0.0](https://semver.org/): the full specification, including pre-release and build metadata rules.
- [GitHub Docs: About protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches): every protection rule and what it enforces.
- [GitHub Docs: Pull requests](https://docs.github.com/en/pull-requests): reviews, merge methods, CODEOWNERS and merge queues.
- [Pro Git: Branching workflows](https://git-scm.com/book/en/v2/Git-Branching-Branching-Workflows): long-running and topic branches explained from first principles.
- [Trunk Based Development](https://trunkbaseddevelopment.com/): a detailed reference on trunk-based practices, release branches and feature flags.
