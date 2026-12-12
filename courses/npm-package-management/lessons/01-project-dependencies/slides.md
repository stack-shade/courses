<!-- layout: title -->
# Project dependencies
## Manifests, lockfiles, and version ranges

**In this lesson:** understand what npm records, how to run project scripts, and how to keep installs repeatable.

???
A project needs to communicate both which dependency versions it accepts and which versions were resolved for an install. We will connect those records to npm scripts and practical update workflows. The examples focus on an application, where committing the lockfile helps teammates and automated builds.

---

<!-- layout: statement -->
# The request, the record, and the install

```mermaid
flowchart LR
  A["package.json: declared ranges"] --> R["npm resolves dependencies"]
  L["package-lock.json: resolved tree"] --> R
  R --> N["node_modules: installed files"]
  N --> C["Application code"]


- **Manifest:** what the project accepts and needs.
- **Lockfile:** the dependency tree resolved for this install.
- **node_modules:** files available to the running project.

???
Think of the manifest as the project’s request and the lockfile as a record of npm’s resolution. The installed files in node_modules are the materialized result used by the application. Removing node_modules does not remove or replace either project record.
```

---

<!-- layout: statement -->
# What goes in package.json?

- **dependencies:** packages commonly needed when the application runs.
- **devDependencies:** tools commonly used to develop or test it.
- **scripts:** named commands teammates can run consistently.
- **peerDependencies** and **optionalDependencies** serve more specific needs.


{
  "scripts": {
    "start": "node index.js",
    "test": "node test.js"
  }
}


Run scripts with `npm run start` and `npm run test`. `npm start` and `npm test` are shortcuts for those names.

???
The manifest contains project metadata as well as dependency declarations and scripts. A test framework is commonly a development dependency, while a package imported at runtime is commonly a runtime dependency. npm makes locally installed command-line tools available to scripts, so a global install is usually unnecessary for a project tool.

---

<!-- layout: statement -->
# Install or reproduce?

| Command | Use it for | What to expect |
| --- | --- | --- |
| `npm install` | Adding or reconciling dependencies | May update the lockfile to reflect changes. |
| `npm update` | Updating packages within declared ranges | Updates the lockfile as needed; does not accept excluded major versions. |
| `npm ci` | A clean, repeatable install, such as in CI | Requires a matching lockfile, removes `node_modules`, and does not rewrite project records. |

**For an application:** commit `package.json` and `package-lock.json` together.

???
Use npm install when you are adding a package or reconciling the manifest and lockfile. Use npm ci when you want a clean install from a lockfile that matches the manifest. If the files do not match, npm ci reports the mismatch rather than repairing the records for you.

---

<!-- layout: statement -->
# Read a version range

Semantic versions use **MAJOR.MINOR.PATCH**. In the convention, major versions may contain incompatible changes; minor and patch releases are intended to be backwards-compatible.

| Range | Practical meaning |
| --- | --- |
| `1.2.3` | Exactly `1.2.3` |
| `~1.2.3` | At least `1.2.3`, below `1.3.0` |
| `^1.2.3` | At least `1.2.3`, below `2.0.0` |
| `^0.2.3` | At least `0.2.3`, below `0.3.0` |

A range sets what may be considered. The lockfile records the current resolution; the range does not guarantee compatibility.

???
A caret range such as ^1.2.3 allows compatible releases below 2.0.0, subject to npm’s range rules. Below 1.0.0, caret ranges are narrower: ^0.2.3 excludes 0.3.0. A range is not a promise that every accepted release will work correctly, so review updates and test them.

---

<!-- layout: statement -->
# Worked example: date-demo

Start the project and install Day.js:

```bash
mkdir date-demo
cd date-demo
npm init -y
npm install "dayjs@^1.11.13"


Set the relevant manifest entries:


{
  "name": "date-demo",
  "version": "1.0.0",
  "private": true,
  "scripts": { "start": "node index.js", "test": "node test.js" },
  "dependencies": { "dayjs": "^1.11.13" }
}


Create `index.js` with `console.log(require("dayjs")("2024-01-01").format("YYYY"));` and `test.js` with `const assert = require("node:assert/strict"); const dayjs = require("dayjs"); assert.equal(dayjs("2024-01-01").format("YYYY"), "2024"); console.log("date test passed");` Then run:

sh
npm install
npm start
npm test
npm ci
npm test


???
The manifest declares a range, while npm records the selected dependency tree in package-lock.json. The example’s scripts print the year and check the expected result. After creating the files, run npm install to reconcile the records, then try npm ci to check the clean-install path.
```

---

<!-- layout: statement -->
# Make dependency changes reviewable

1. Change a dependency with an npm command rather than editing the lockfile by hand.
2. Inspect both `package.json` and `package-lock.json` after installing or updating.
3. Review unexpected transitive changes; the lockfile includes packages your dependencies need too.
4. Run project tests, then commit the intended manifest and lockfile changes together.
5. Keep relevant npm settings consistent when using `npm ci`.

???
A lockfile can change when npm resolves a dependency tree, including changes to transitive packages. Review the diff to understand what changed instead of treating it as noise. A lockfile improves repeatability, but platform-specific dependencies and configuration can still affect an install.

---

<!-- layout: statement -->
# Trade-offs and common mistakes

**Choose ranges deliberately:** a narrower range offers more control but may delay compatible fixes; a broader range relies on a dependable update and test process.

Avoid these shortcuts:

- Committing the manifest but forgetting the application’s lockfile.
- Assuming `npm update` selects every newest release.
- Running `npm ci` after changing only the manifest; reconcile first with `npm install`.
- Treating a lockfile as a security review or a version range as a compatibility guarantee.
- Using a global tool when a local project tool and script are appropriate.

???
Range choice depends on a package’s compatibility promises and the project’s release practices. Updating dependencies is not a substitute for reviewing changes and running tests. A lockfile records a resolution; it does not certify that dependencies are safe, maintained, or appropriate.

---

<!-- layout: statement -->
# Practise in a disposable project

- Install a package as a development dependency. Find its manifest entry and the file that records the resolved tree.
- Add a `check` script that runs `node test.js`, then run `npm run check`.
- Change a dependency range. Compare what happens with `npm ci` before and after reconciling the lockfile with `npm install`.
- Explain why a library should test updates that its ranges allow.

???
Use a disposable project or a clean version-control branch for these exercises. Notice which file records the declared range and which records npm’s resolution. Be ready to explain why an allowed update still needs testing.

---

<!-- layout: recap -->
# Keep the project request and resolution aligned

- `package.json` declares dependency requirements and named scripts.
- `package-lock.json` records the resolved dependency tree; `node_modules` holds installed files.
- Choose ranges intentionally, review changes, and run tests.
- Commit the manifest and lockfile together for an application; use `npm ci` for a clean install from a matching lockfile.

???
Keep the three-part model in mind: the manifest expresses intent, the lockfile records resolution, and node_modules contains installed files. Use npm install to add or reconcile dependencies and npm ci to reproduce a clean install from a matching lockfile. Review dependency changes and test them before relying on them.
