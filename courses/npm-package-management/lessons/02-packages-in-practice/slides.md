<!-- layout: title -->
# Packages in Practice
## Workspaces, publishing, and supply-chain basics

npm & Package Management · Module 2

???
Related packages can be easier to develop together, but local convenience does not replace clear package boundaries. We will connect workspaces, release checks, and dependency care in one practical workflow.

---

<!-- layout: statement -->
# One repository, several package boundaries

```mermaid
flowchart TD
  R[Repository root] --> L[Root package-lock.json]
  R --> M[packages/math]
  R --> D[packages/demo]
  D -->|declares @shade/math| M
  R --> N[Root node_modules and workspace links]


- The root coordinates selected workspaces.
- Each package keeps its own manifest and identity.
- The lockfile records resolved dependency choices.

???
A package is a directory described by a `package.json`, and a monorepo holds multiple packages in one repository. npm workspaces let the root manage selected package directories together. The manifest, lockfile, and packed package describe different aspects of the project.
```

---

<!-- layout: statement -->
# Workspaces: link locally, declare explicitly

- Add package directories to the root `workspaces` field.
- Give each workspace a name, version, and its own dependencies and scripts.
- Declare a local package dependency by its package name and compatible version.
- Run a script in one workspace with `npm run <script> --workspace <name>`.
- For scripts that some workspaces may lack, consider `--if-present`.

???
Installing from the root sets up workspace packages so they can be linked into the installation. Still declare a dependency in the consuming package; do not rely on npm's shared `node_modules` layout. Workspaces are most useful when packages change together and benefit from shared development tooling.

---

<!-- layout: statement -->
# Try the prepared workspace

From the repository root, with the example packages and lockfile in place:

```bash
npm ci
npm run start --workspace @shade/demo
npm pack --dry-run ./packages/math


Expected demo output:

text
5


`npm ci` removes the existing `node_modules` directory before installing.

???
The demo imports `@shade/math` through its declared dependency and should print `5`. The pack dry run reports the files npm proposes to include, so inspect that output rather than assuming the local repository layout matches the published package. Use `npm ci` when you are ready for a clean install and the manifest and lockfile agree.
```

---

<!-- layout: statement -->
# Treat publishing as a release boundary

Before a real release, check:

- Package name, version, documentation, and intended access.
- Proposed files with `npm pack --dry-run`.
- Scoped-package access; `--access public` is the documented option for a public scoped package.
- That you are targeting the intended package, account, and registry.

A dry run inspects contents; it does not publish or verify every release condition.

???
A package needs a name and version, and a scoped package's access should be an intentional choice. The `files` field can help specify included files, but npm's inclusion rules also apply, so inspect the proposed package contents. Publishing has registry consequences; do not run a real publish command just to test the example.

---

<!-- layout: statement -->
# Reproducible installs and audit reports

- Commit the lockfile and review it alongside manifest changes.
- `npm ci` requires the manifest and lockfile to agree, installs from the lockfile, and does not rewrite it.
- `npm audit` reports known vulnerability information for the dependency tree.
- Review advisory details, proposed changes, and tests before accepting a fix.
- Avoid routine use of `npm audit fix --force`; it can allow changes outside intended ranges.

???
A lockfile helps npm reproduce resolved dependency choices, but platform, runtime, optional dependencies, and install scripts can still matter. An audit report is evidence to investigate, not proof that a project is safe or unsafe. Review lockfile changes and test after dependency updates.

---

<!-- layout: statement -->
# Choose a repository structure deliberately

| Approach | Benefit | Cost or risk |
|---|---|---|
| Workspaces in one repository | Develop related packages together; share root tooling | Shared changes and scripts can affect several packages |
| Separate repositories | Independent permissions and release schedules | Cross-repository changes need coordination |
| Commit a lockfile | Records resolved dependency choices | Must stay in sync with manifests and be reviewed |
| Public scoped package | Available to public consumers | Contents and metadata are exposed |

???
Workspaces are not automatically the right choice for every team. Separate repositories can be simpler when packages have unrelated release schedules, access controls, or toolchains. Make the trade-off based on how the packages are developed and released.

---

<!-- layout: statement -->
# Avoid the common traps

- A local workspace link is not a substitute for a declared dependency.
- Do not edit the lockfile by hand; use npm, then review the generated change.
- A package that works in the monorepo may fail if it relies on undeclared files or dependencies.
- Lockfile integrity checks do not prove downloaded code is trustworthy.
- Review unexpected dependency changes and installation scripts; keep credentials and local secrets out of the repository and package.

???
Local workspace setup can hide packaging problems because consumers install the packed package, not the whole repository. Installation lifecycle scripts may execute code, so understand the dependencies and changes you accept. Keep secrets out of both source control and published files.

---

<!-- layout: statement -->
# Practise the release workflow

1. Add a small `test` script to `@shade/math` and verify `add`.
2. Add a root script to run workspace tests; use `--if-present` if some workspaces may not define one.
3. Add a README, run `npm pack --dry-run ./packages/math`, and inspect the proposed files.
4. Change a dependency, run `npm install`, review the lockfile diff, then verify a clean `npm ci`.
5. Run `npm audit`; note what the report tells you and what it cannot establish.

???
Practise the checks locally without publishing the package. Look at the actual files and lockfile changes rather than relying only on a successful command. Use tests to help decide whether a dependency update is acceptable.

---

<!-- layout: recap -->
# Make package decisions visible

- Workspaces coordinate related packages; declare their dependencies explicitly.
- A committed lockfile and `npm ci` support consistent clean installs when manifests agree.
- Inspect package contents, version, name, and access before a release.
- Use audit findings to investigate, review changes, and test—not as a security verdict.

???
These practices reduce avoidable inconsistency and release risk, but they do not remove the need for judgment. Define package boundaries, review what consumers will receive, and respond thoughtfully to dependency reports. Your next step is to practise this workflow in the example monorepo.
