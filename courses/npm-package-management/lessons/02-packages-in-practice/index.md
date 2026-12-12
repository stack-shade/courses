---
title: "Packages in Practice: Workspaces, Publishing, and Supply-Chain Basics"
slug: "02-packages-in-practice"
number: 2
module: "packages-in-practice"
summary: "Build a small npm workspace, prepare a package for publishing, and use lockfiles and audits to make dependency work more reliable."
objectives:
  - "Explain how npm workspaces connect packages in a monorepo."
  - "Prepare a package for publication and choose its access intentionally."
  - "Use lockfiles and npm ci to make installs more consistent."
  - "Use npm audit as one part of dependency risk management."
prerequisites: []
estimatedMinutes: 25
status: "draft"
sources:
  - title: "npm CLI Documentation"
    url: "https://docs.npmjs.com/cli/v11/"
  - title: "package.json Documentation"
    url: "https://docs.npmjs.com/cli/v11/configuring-npm/package-json"
  - title: "Semantic Versioning"
    url: "https://semver.org/"
---


## Why this matters

Imagine a team keeps three related JavaScript projects in separate folders: a small math library, a demo app, and a test tool. A developer changes the library but forgets to update the copy used by the demo. Another teammate installs a newer dependency version and gets a different result. When the library is finally ready to share, no one is sure which files will be published or whether the package should be public.

npm workspaces, lockfiles, and publishing checks help address these problems. They do not remove the need for clear decisions. You still need to define package boundaries, select versions, review what you publish, and respond thoughtfully to security reports.

This lesson connects those everyday tasks. You will make a small monorepo, run one workspace from another, and see how to prepare for a release without accidentally publishing anything.

## Mental model

A **package** is a directory described by a `package.json`. It can be an application, a library, or another reusable unit. A **monorepo** is a repository that holds multiple packages. npm **workspaces** let a root project manage selected package directories together.

Think of the root as the project’s coordinator. It can have its own scripts and configuration, and it records the shared dependency graph in a root lockfile. Each workspace still has its own `package.json` to describe its name, version, dependencies, and scripts. A workspace dependency should be declared explicitly; do not rely on a package being incidentally available because npm placed it in a shared `node_modules` directory.

```mermaid
flowchart TD
  R[Repository root] --> L[Root package-lock.json]
  R --> M[packages/math]
  R --> A[packages/demo]
  A -->|declares @shade/math dependency| M
  R --> N[Root node_modules]
```

A lockfile records the resolved dependency tree for an install. It helps npm reproduce that tree when the relevant manifests and environment allow it. It is not a guarantee that every machine behaves identically: operating system, CPU, Node.js and npm versions, optional dependencies, and install scripts can matter.

A release is another boundary. The files in your working directory are not necessarily the files that consumers receive. Check the package contents and access setting before publishing. Treat a lockfile, a package manifest, and the packed package as different views of the same project: the lockfile describes resolved dependencies, the manifest describes package intent, and the packed files define what a consumer gets.

## Workspaces and monorepos

In the root `package.json`, the `workspaces` field tells npm which package directories belong to the project. When you install from the root, npm installs dependencies for the project and links workspace packages into the installation. That link lets one workspace use another by its declared package name, while both remain editable in the same repository.

For a local package dependency, give the library a name and version, then declare that name and a compatible version in the consuming workspace. Keep the dependency declaration even though the package is local. It documents the relationship and makes it possible for tools and other developers to understand the package graph.

You can target a script at a workspace using `npm run <script> --workspace <name>` (or the `-w` option). Root scripts can also run commands across workspaces. Be deliberate when doing that: a script run across many packages may fail if some do not define it. npm provides `--if-present` for commands where missing scripts should be skipped.

```mermaid
flowchart LR
  D[Run npm command at root] --> S[Select workspace]
  S --> P[Read workspace package.json]
  P --> X[Run script or resolve dependency]
  X --> O[Observe result in that package]
```

Workspaces are useful when packages change together and benefit from a shared development setup. They are not automatically the right choice for every repository. Separate repositories can be simpler when projects have unrelated release schedules, access controls, or toolchains.

## Publishing and package access

Publishing makes a package available through a registry. Before a release, check the package name, version, files, documentation, and access level. A package needs a name and version in its manifest. For scoped names, such as `@shade/math`, decide whether the package should be public or restricted according to your organization’s needs and npm account or organization configuration. To publish a scoped package publicly, npm documents the `--access public` option.

The `files` field in `package.json` can help specify which files should be included. npm also applies its package inclusion rules, so do not assume the field alone proves what will ship. Use `npm pack --dry-run` to inspect the proposed package contents. This is a check, not a substitute for reading the output.

A released version is part of your users’ dependency history. Choose version numbers intentionally: a patch release signals a compatible fix, a minor release adds compatible functionality, and a major release signals an incompatible change. If you discover a problem after release, plan a new version or deprecation rather than assuming you can silently replace what users installed.

```mermaid
flowchart TD
  C[Check manifest and version] --> P[Inspect packed files]
  P --> A[Confirm intended access]
  A --> T[Run release checks]
  T -->|ready| U[Publish deliberately]
  T -->|not ready| C
```

Publishing is an external action, not merely a local build step. A dry run can help inspect a package, but it does not confirm that every registry permission, credential, or release condition is correct. Do not run a real publish command until you have checked the target package and are ready to release it.

## Audit, reproducibility, and supply-chain basics

Commit the project’s lockfile so teammates and automated builds can use the recorded dependency resolution. For a clean install in a project with a lockfile, `npm ci` is designed for automated environments. It requires the manifest and lockfile to agree, removes an existing `node_modules` directory, and does not rewrite the lockfile. If the manifests and lockfile are out of sync, resolve that deliberately—often by installing with npm and reviewing the resulting lockfile—then commit the change.

`npm audit` checks the dependency tree against vulnerability information available to npm. An audit report is a starting point for investigation, not a verdict on whether your application is safe. A reported issue may depend on how a package is used; an unreported issue may still exist. Review the affected package, advisory details, available fixes, and the changes a fix would make.

`npm audit fix` can update dependencies when npm determines that changes fit the project’s declared ranges. Review the resulting manifest and lockfile changes and run your tests. Avoid treating `--force` as a routine repair: it can permit updates outside the ranges you intended, including changes that may be incompatible.

```mermaid
flowchart LR
  J[package.json] --> I[npm install]
  I --> K[Review and commit lockfile]
  K --> C[npm ci in clean environment]
  K --> A[npm audit]
  A --> R[Review advisories and proposed changes]
  R --> T[Update, test, and commit]
```

Lockfile integrity information helps npm check that downloaded package data matches recorded information; it does not establish that the package’s code is trustworthy. Supply-chain care also means checking package identity, reviewing unexpected dependency changes, limiting unnecessary dependencies, and understanding that installation lifecycle scripts may execute code. Keep credentials out of repositories, and do not publish secrets or local configuration files.

## Worked example

This example assumes a Bash-like terminal, Node.js and npm are installed, and the installed npm version supports workspaces. Check with `node --version` and `npm --version`; exact version output depends on your machine.

Create a root project with two workspaces: a small library and a demo app.

```sh
mkdir -p shade-lab/packages/math/src shade-lab/packages/demo
cd shade-lab
```

Create the root manifest. The root is private so it cannot be published by mistake; the workspaces are the package directories npm should manage.

```sh
cat > package.json <<'EOF'
{
  "name": "shade-lab",
  "private": true,
  "workspaces": ["packages/*"]
}
EOF
```

Give the library a package name, version, and public entry point.

```sh
cat > packages/math/package.json <<'EOF'
{
  "name": "@shade/math",
  "version": "1.0.0",
  "type": "module",
  "exports": "./src/index.js"
}
EOF

cat > packages/math/src/index.js <<'EOF'
export function add(a, b) {
  return a + b;
}
EOF
```

Now make the demo depend on the library. The version range is compatible with the local library’s `1.0.0` version. The explicit dependency matters: it records that the demo relies on `@shade/math`.

```sh
cat > packages/demo/package.json <<'EOF'
{
  "name": "@shade/demo",
  "version": "1.0.0",
  "private": true,
  "type": "module",
  "dependencies": {
    "@shade/math": "1.0.0"
  },
  "scripts": {
    "start": "node index.js"
  }
}
EOF

cat > packages/demo/index.js <<'EOF'
import { add } from "@shade/math";

console.log(add(2, 3));
EOF
```

Install from the root:

```sh
npm install
```

npm creates or updates the root lockfile and sets up the workspace installation. The exact informational output varies by npm version and machine. Now run the demo script in its workspace:

```sh
npm run start --workspace @shade/demo
```

Expected output:

```text
5
```

This result shows that the demo imports the named library through the project’s workspace setup. It is not a reason to omit the dependency declaration or lockfile.

Inspect the package that would be packed for the library:

```sh
npm pack --dry-run ./packages/math
```

The command reports the files npm proposes to include; the list and summary depend on the npm version and package contents. Check that the entry point and manifest are present and that unrelated files are absent. If a file should not ship, adjust the package contents or inclusion rules and inspect again.

Next, test a clean install from the root:

```sh
npm ci
```

This uses the root lockfile and should complete when the lockfile matches the manifests and the install can be satisfied in your environment. It removes the existing `node_modules` first, so avoid running it while you need that directory’s current contents. Run the demo again afterward to verify the install:

```sh
npm run start --workspace @shade/demo
```

Expected output:

```text
5
```

You can inspect known vulnerability reports with:

```sh
npm audit
```

Results depend on the dependency tree and current advisory data. A nonzero exit status can indicate findings; read the report rather than assuming a particular result. If you are preparing a real public release of the library, the command below would publish it, so run it only after confirming the account, package name, version, files, and access:

```sh
cd packages/math
npm publish --access public
```

Do not run that final command just to test the example. A real publish has registry consequences. For practice, the dry-run inspection above is the appropriate step.

## Trade-offs and failure modes

| Choice | Benefit | Cost or risk |
|---|---|---|
| Workspaces in one repository | Develop related packages together; share root tooling | Shared changes and scripts can affect several packages |
| Separate repositories | Independent permissions and release schedules | Cross-repository changes require coordination |
| Commit a lockfile | Records resolved dependency choices for installs | It must be reviewed and kept in sync with manifests |
| Run `npm audit fix` | May apply available compatible updates | It changes the dependency tree and still needs testing |
| Publish a scoped package publicly | Makes a library available to public consumers | Anyone may be able to install it; contents and metadata are exposed |

A workspace link can make local development feel seamless, but it can hide a packaging problem. A consumer installs the packed package, not your whole repository. If the package relies on an undeclared dependency, a root-only file, or a build artifact that was never generated, it may work locally and fail after installation.

A clean `npm ci` is a useful consistency check, not a promise of identical behavior on every platform. Native modules, optional dependencies, scripts, and environment-specific configuration can differ. Test on the platforms your project supports and be clear about the Node.js versions you support.

An audit fix also has trade-offs. A fix can update transitive packages and change behavior even if your own source code is unchanged. Compare the lockfile diff, test the application, and document why you accept or defer a change.

## Common mistakes

- **Declaring a workspace but not its dependency.** A package may appear to work because of the repository’s installation layout. Add the dependency to the consuming workspace manifest.
- **Editing the lockfile by hand.** Use npm to update it, then inspect and commit the generated change.
- **Using `npm install` in automation without considering the lockfile.** For a clean, lockfile-based install, use `npm ci` and fix manifest-lockfile mismatches intentionally.
- **Publishing from the repository root by accident.** Mark a non-package root as private, and inspect the target package before publishing.
- **Assuming a dry run proves a release will succeed.** It can inspect package contents, but it does not prove credentials, permissions, or all registry conditions.
- **Applying every audit fix without review.** Read advisories and diffs, then test the project.
- **Treating “no audit findings” as “secure.”** Audit data has limits; continue reviewing dependencies and package changes.

## In an interview

**What problem do npm workspaces solve?**  
They let one npm project manage multiple local packages together. npm can install their dependencies and link workspace packages, while each package retains its own manifest and identity.

**Why commit a lockfile if `package.json` already lists dependencies?**  
The manifest describes the dependency requirements. The lockfile records a resolved tree, helping installations use consistent dependency choices. Both matter, and they should be reviewed together.

**Does `npm audit` prove a project is safe?**  
No. It reports known vulnerability information for the dependency tree. It is useful evidence, but it cannot establish that all code is safe or that every risk is known.

**How do you reduce the chance of publishing the wrong files?**  
Inspect the package with `npm pack --dry-run`, confirm the package name and version, and check the intended access before running a real publish command.

## Practice

1. Add a `test` script to `@shade/math` that runs a small assertion for `add`.
2. Add a root script that runs workspace tests, using `--if-present` if some workspaces may not have tests.
3. Run `npm pack --dry-run ./packages/math`. Add a `README.md` and inspect the proposed contents again.
4. Change a dependency manifest, run `npm install`, and review the lockfile diff. Then try `npm ci` after restoring or resolving any mismatch.
5. Run `npm audit` and write down what the report does—and does not—tell you.

## Recap

Workspaces coordinate related packages in one repository, but package dependencies should still be declared explicitly. A root lockfile records resolved dependency choices, and `npm ci` provides a clean lockfile-based install when manifests and lockfile agree. Before publishing, inspect the package contents, version, name, and access. Use `npm audit` to investigate known advisories, then review proposed changes and test them. These practices improve consistency and reduce avoidable release risk; they do not replace judgment.

## Further reading

- [npm workspaces](https://docs.npmjs.com/cli/v11/using-npm/workspaces)
- [package.json fields](https://docs.npmjs.com/cli/v11/configuring-npm/package-json)
- [npm publish](https://docs.npmjs.com/cli/v11/commands/npm-publish)
- [npm ci](https://docs.npmjs.com/cli/v11/commands/npm-ci)
- [npm audit](https://docs.npmjs.com/cli/v11/commands/npm-audit)
