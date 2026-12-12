---
title: "Project dependencies: manifests, lockfiles, and version ranges"
slug: "01-project-dependencies"
number: 1
module: "project-dependencies"
summary: "Learn how package.json, npm scripts, lockfiles, and semantic version ranges work together to make JavaScript projects manageable and repeatable."
objectives:
  - "Explain the purpose of package.json and package-lock.json."
  - "Install and update dependencies while keeping project changes reviewable."
  - "Define npm scripts and choose suitable dependency version ranges."
  - "Use a lockfile to reproduce an application's dependency tree."
prerequisites: []
estimatedMinutes: 35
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

Imagine your team builds a small date-formatting feature. It works on your laptop, so you commit the code. A teammate checks out the project, installs its dependencies, and gets a different result—or the project does not start at all. The code may be correct; the problem could be that the project never clearly recorded what it needs or how to reproduce the installed dependency tree.

npm gives a project two related records. `package.json` describes the project and declares dependencies using version ranges. `package-lock.json` records the resolved dependency tree for a particular installation. npm scripts provide named commands for common work such as starting the app and running tests.

Understanding the difference matters whether you are joining a team or publishing a package. A manifest without a suitable lockfile can leave an application’s installs less predictable. A lockfile without a thoughtful manifest can preserve a dependency choice without explaining the range the project intends to accept. Poorly chosen ranges can also allow updates that are too broad—or prevent useful updates.

This lesson uses a small Node.js project to show how these parts fit together. The commands assume npm and Node.js are installed, and that the project is an application rather than a reusable library. Exact installation output can vary by npm version, operating system, and registry state; the example focuses on the files and behavior you can inspect.

## Mental model

Think of npm as working with a request and a record. The manifest says what the project accepts; the lockfile records what npm selected for this install. The installed files in `node_modules` are the materialized result used by your running code.

```mermaid
flowchart LR
  A[package.json: dependency ranges] --> R[npm resolves dependencies]
  L[package-lock.json: resolved tree] --> R
  R --> N[node_modules]
  N --> C[Application code]
```

These files have different jobs. Editing a dependency range in `package.json` changes the project’s request. Updating the lockfile changes the recorded resolution. Removing `node_modules` removes installed files, not either of those project records.

A dependency tree may include packages your code imports directly and packages those dependencies need. For example, your project might depend on a date library, which itself depends on other packages. npm resolves a tree that satisfies the declared constraints, subject to npm’s resolution rules and the available package versions. The lockfile helps record that result so another install can recreate it.

That is the practical distinction: the manifest communicates intent, the lockfile records resolution, and `node_modules` is an install location. Do not treat any one of them as a substitute for the others.

## package.json and npm scripts

`package.json` is the project manifest. It can contain the project’s name and version, scripts, dependencies, and other metadata. For everyday work, focus first on the sections that describe what the project needs and what commands teammates should run.

Dependencies your application needs at runtime belong in `dependencies`. Tools used to develop or test the project, but not needed to run it, commonly belong in `devDependencies`. For example, a test framework is usually a development dependency. A package that your application imports while it runs is usually a runtime dependency. These are useful conventions, not a substitute for checking a package’s role in your particular project.

You can install a package for runtime use with `npm install package-name`. Use `npm install --save-dev package-name` (or `npm install -D package-name`) for a development dependency. In standard npm configurations, the command updates the manifest and lockfile as part of the install. Project configuration and command-line flags can affect what gets saved, so inspect the resulting changes rather than assuming.

Scripts are named commands in the manifest:

```json
{
  "scripts": {
    "start": "node index.js",
    "test": "node test.js"
  }
}
```

Run a named script with `npm run start` or `npm run test`. npm also provides `npm start` and `npm test` shortcuts for those commonly used names. Scripts help teammates use consistent commands without memorizing each tool’s arguments. When a project script runs, npm makes locally installed command-line tools available on the script’s path; you usually do not need a global install to call a project tool.

A package can also declare `peerDependencies` when it is designed to work alongside a host package supplied by the consumer, such as a plugin. `optionalDependencies` are allowed to fail installation without necessarily failing the entire install. Those fields solve different needs; do not put every dependency in `dependencies` by default.

## Install, update, and lock dependencies

Use `npm install` when you want npm to install or reconcile dependencies for a project. Adding a package by name can update `package.json` and `package-lock.json`; running it in an existing project installs dependencies described by the project files and may update the lockfile to reflect changes. Review both files after an install or update.

The lockfile captures the resolved versions of packages in the tree, including transitive dependencies. For registry packages it can also record integrity information used to verify package content. It is not a second manifest: it does not express the project’s intended version range in place of `package.json`.

For an application, commit the lockfile alongside the manifest so teammates and automated builds can use the same recorded resolution. `npm ci` is intended for clean, repeatable installs in automated environments. It requires a lockfile, removes an existing `node_modules` directory, and fails if the lockfile does not match the dependency declarations in `package.json`. It does not rewrite the manifest or lockfile to repair the mismatch. If the lock was created using options that affect dependency-tree shape, such as `legacy-peer-deps`, use consistent settings for `npm ci`; a project `.npmrc` can help make that setting explicit.

`npm update` updates installed packages within the ranges declared in the manifest and updates the lockfile as needed. That is not the same as deciding to accept a new major version: a range that excludes that major will not include it. Review updates, run tests, and commit the resulting lockfile change deliberately.

The relationship looks like this:

```mermaid
flowchart TD
  M[Edit manifest or request install] --> I[npm install resolves tree]
  I --> P[package.json records declared range]
  I --> L[package-lock.json records resolution]
  L --> CI[npm ci uses the recorded tree]
  CI --> T[Run tests in a clean install]
```

A lockfile improves repeatability, but it does not promise that every system has identical installed files in every circumstance. Optional or platform-specific dependencies, npm configuration, Node.js versions, and operating-system differences can affect what is installed or how it runs. Keep the relevant tool versions and configuration in mind when diagnosing differences.

Here is a compact animation of the two-file idea:

```json
{
  "frames": [
    {
      "label": "Declare",
      "text": "package.json says which dependency ranges the project accepts."
    },
    {
      "label": "Resolve",
      "text": "npm selects a dependency tree and records it in package-lock.json."
    },
    {
      "label": "Recreate",
      "text": "npm ci uses the lockfile for a clean project install."
    }
  ]
}
```

## Semantic versioning and dependency ranges

Semantic versioning commonly writes a release as `MAJOR.MINOR.PATCH`, such as `1.4.2`. In the convention, a major version indicates incompatible changes, a minor version adds backwards-compatible functionality, and a patch version makes backwards-compatible fixes. A version number is useful only to the extent that the package follows the convention; do not assume a project’s version alone proves that an update is safe.

npm accepts version ranges in dependency declarations. A range is a constraint, not a promise that npm will automatically install every new release. The lockfile records the particular resolution for the current project install.

| Declaration | Practical meaning |
| --- | --- |
| `"1.2.3"` | Request exactly version `1.2.3`. |
| `"~1.2.3"` | Accept versions from `1.2.3` up to, but not including, `1.3.0`. |
| `"^1.2.3"` | Accept compatible versions from `1.2.3` up to, but not including, `2.0.0`. |
| `"^0.2.3"` | Accept versions from `0.2.3` up to, but not including, `0.3.0`. |

The caret range behaves more narrowly for versions below `1.0.0`: `^0.2.3` does not allow `0.3.0`, and `^0.0.3` allows only patch-level changes from `0.0.3`. This narrower behavior reflects that pre-1.0 packages may make breaking changes without reaching `1.0.0`. Prerelease versions also have range-matching rules; if your project intentionally uses prereleases, check the npm semver documentation rather than assuming a normal range includes them.

A range expresses which releases may be considered; it does not mean a normal install rewrites your project to the newest imaginable version. The selected result also depends on the lockfile, npm command, package availability, and other constraints in the dependency tree. For an application, a team often commits a lockfile and updates it through reviewed changes. For a published library, consumers generally resolve your declared ranges in their own projects, so choosing ranges is part of the compatibility contract.

```mermaid
flowchart LR
  V[Declared range] --> C{Does candidate satisfy range?}
  C -->|Yes| S[Candidate may be selected]
  C -->|No| X[Candidate is excluded]
  S --> L[Lockfile records current resolution]
  L --> U[Reviewed install or update changes resolution]
```

One more animation summarizes a release range:

```json
{
  "frames": [
    {
      "label": "Starting point",
      "text": "A project declares ^1.2.3."
    },
    {
      "label": "Allowed range",
      "text": "Compatible releases below 2.0.0 may satisfy this range."
    },
    {
      "label": "New major",
      "text": "Version 2.0.0 is outside the declared range and needs an intentional range change."
    }
  ]
}
```

## Worked example

Create a small application that prints the year of a date using Day.js. The example assumes an npm version that supports the commands shown and access to the npm registry. The resolved Day.js version may differ across dates or environments; the declared range and committed lockfile are the important records.

Start a project and install the dependency:

```sh
mkdir date-demo
cd date-demo
npm init -y
npm install "dayjs@^1.11.13"
```

npm creates a manifest and lockfile. Now add the scripts and mark the project as an application that should not be published accidentally. The following is the complete relevant manifest; replace the generated `package.json` with it:

```json
{
  "name": "date-demo",
  "version": "1.0.0",
  "private": true,
  "scripts": {
    "start": "node index.js",
    "test": "node test.js"
  },
  "dependencies": {
    "dayjs": "^1.11.13"
  }
}
```

Create `index.js`:

```js
const dayjs = require("dayjs");

console.log(dayjs("2024-01-01").format("YYYY"));
```

Create `test.js`:

```js
const assert = require("node:assert/strict");
const dayjs = require("dayjs");

assert.equal(dayjs("2024-01-01").format("YYYY"), "2024");
console.log("date test passed");
```

Then reconcile the install and run the scripts:

```sh
npm install
npm start
npm test
```

Expected application output:

```text
2024
date test passed
```

The exact messages printed by npm while installing depend on the npm version and whether packages are already present. The two application lines are the expected output from the code. The date string is explicitly supplied in this example; for a real project that accepts user input, validate dates and decide how invalid input should be handled.

Check that `package.json` still declares the range and that `package-lock.json` exists. Commit both files for this application. To check the clean-install path, run:

```sh
npm ci
npm test
```

The test should again print `date test passed`. `npm ci` replaces the existing `node_modules` directory, so do not use it when you need to preserve untracked changes inside that directory. If you change the manifest but forget to update the lockfile, `npm ci` should report the mismatch rather than silently making a new lockfile for you. Run `npm install`, inspect the changes, and then commit the consistent files.

## Trade-offs and failure modes

There is no single version range that is best for every project. A narrow range gives maintainers more control over accepted releases, but can keep a project from receiving compatible fixes until someone changes the range. A broader range can make compatible releases available to the resolver, but requires a reliable update and test process. Choose ranges based on the package’s compatibility promises and the project’s release practices.

Lockfiles make application installs more reproducible, but they add a file that must be maintained. If a dependency change is intentional, a lockfile diff may include transitive changes too. Review those changes rather than dismissing them as noise. If a large unexpected tree change appears, check which command ran, whether the manifest changed, and whether npm configuration or version changed.

A lockfile is not a security review. It records a resolution; it does not certify that every dependency is safe, maintained, or appropriate. Likewise, `npm update` is not a replacement for reading release notes and running tests. Use your team’s review and security processes when introducing or changing dependencies.

## Common mistakes

- **Treating `package.json` and the lockfile as duplicates.** The manifest declares ranges; the lockfile records a resolution. Keep both roles clear.
- **Committing `package.json` but forgetting `package-lock.json`.** For an application, teammates may then resolve a different dependency tree.
- **Assuming `npm update` changes every dependency to its newest release.** Updates remain constrained by declared ranges and other resolution requirements.
- **Using a global tool when the project already has a local one.** Prefer a project script so the command and tool dependency are visible to teammates.
- **Editing the lockfile by hand.** Use npm commands to update it, then review the generated diff.
- **Running `npm ci` after changing only the manifest.** First reconcile the manifest and lockfile with `npm install`, inspect the changes, and commit them together.
- **Assuming a version range guarantees compatibility.** The range states what npm may accept; it cannot guarantee that a package release follows semver correctly.

## In an interview

**What is the difference between `package.json` and `package-lock.json`?**  
`package.json` declares project metadata, scripts, and dependency requirements, commonly as version ranges. `package-lock.json` records the resolved dependency tree for the project install. For an application, both are typically committed so contributors have the intent and a repeatable resolution.

**When would you use `npm ci` instead of `npm install`?**  
Use `npm ci` for a clean install based on a committed lockfile, such as in continuous integration. It removes `node_modules`, requires the lockfile to match the manifest, and does not update those files. Use `npm install` when adding or reconciling dependencies and updating the project records.

**What does `^1.2.3` allow?**  
It allows compatible releases at or above `1.2.3` and below `2.0.0`, subject to npm’s range rules. It is not a guarantee that every permitted version will work correctly with the project.

## Practice

1. In a disposable project, install a package as a development dependency. Find the manifest entries and identify which file records the resolved tree.
2. Add a `check` script that runs `node test.js`. Run it with `npm run check`. What changes if you alter the script name?
3. Change a dependency range, then run `npm ci` before updating the lockfile. Observe the result. Reconcile the files with `npm install` and compare the changes.
4. Explain why a library author should test compatible dependency updates even when the package’s range accepts them.

For each exercise, make changes in a disposable project or a clean version-control branch. Keep the manifest and lockfile changes together when they

## Recap

- Identify the input and constraints before choosing a technique.
- Apply package.json and npm scripts with explicit assumptions.
- Compare options by correctness, cost, and failure handling.
- Verify the result with a repeatable check.

## Further reading

- [npm CLI Documentation](https://docs.npmjs.com/cli/v11/)
- [package.json Documentation](https://docs.npmjs.com/cli/v11/configuring-npm/package-json)
- [Semantic Versioning](https://semver.org/)
