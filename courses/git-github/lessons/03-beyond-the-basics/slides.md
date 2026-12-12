<!-- layout: title -->
# Beyond the Basics
## Rebase, Cherry-Pick, Revert, and Recovery

**In this lesson:** choose the right way to replay, apply, undo, or recover Git history.

- Understand what changes in the commit graph
- Protect work before changing local history
- Make team-friendly integration choices

???
The same code change can be handled in several ways, but each Git operation affects history differently. We will build a mental model first, then use it to choose safer commands.

---

<!-- layout: statement -->
# Commits form a graph; branches are movable names

```mermaid
flowchart LR
  A[Shared base A] --> B[main: team update B]
  A --> C[feature: work C]
  B --> Cp[feature: replayed work C-prime]
  C -. replayed as a new commit .-> Cp


- A commit points to its parent; a branch names a commit.
- Replaying a commit on a different parent creates a different commit ID.
- Adding a commit and moving a branch name are not the same operation.

???
A branch is a convenient name for a commit, not a separate copy of the history. In this example, rebase replays feature work after the team update, creating a new commit with a new identity.
```

---

<!-- layout: statement -->
# Rebase: replay your commits on a new base

```bash
git switch feature/health-check
git rebase main


- Useful for a focused branch that needs newer work before review.
- Git replays commits in order; incompatible edits can pause for conflict resolution.
- Resolve and stage the files, then run `git rebase --continue`; use `git rebase --abort` to return to the starting state.
- Rebase changes commit identities. Coordinate before rewriting commits others use.

???
Rebase can make a branch’s history linear, but it does so by replaying commits rather than moving them unchanged. That is often manageable on private work and potentially disruptive on shared work.
```

---

<!-- layout: statement -->
# Cherry-pick applies; revert records an undo

| Operation | What it does | A useful case |
|---|---|---|
| Cherry-pick | Applies selected commit changes to the current branch; creates new commit(s) | Bring one fix to a maintenance branch |
| Revert | Adds a commit that reverses an earlier change; keeps the original commit | Undo a change on a shared branch |

```bash
git cherry-pick abc1234
git cherry-pick -x abc1234
git revert abc1234


`-x` adds the source commit reference to the cherry-pick message. A cleanly applied patch may still depend on other commits; inspect and test it.

???
Cherry-pick does not move or remove the original commit; it applies its change on the branch you currently have checked out. Revert preserves the earlier commit and makes the undo visible to teammates as a new commit.
```

---

<!-- layout: statement -->
# Recover with reflog; choose reset carefully

- `git reflog` shows recent local movements of references, including where `HEAD` pointed.
- If you find a commit worth keeping, create a rescue branch at its commit ID before deciding what to do next.
- Reset moves the current branch pointer:

| Mode | Index | Working tree |
|---|---|---|
| `--soft` | Kept as-is | Kept as-is |
| `--mixed` (default) | Updated | Kept as-is |
| `--hard` | Updated | Updated to match target |

`--hard` can discard tracked edits. Reflog is local, can expire, and does not normally recover uncommitted file contents.

???
Reflog can help locate a recent commit that no branch currently names, but it is not a remote backup. Reset changes the current branch pointer, and the mode determines what happens to staged and working files.

---

<!-- layout: statement -->
# Worked example: try all three operations

Run in a new directory with a Git version that supports `git init -b`:

```bash
mkdir git-beyond-demo
cd git-beyond-demo
git init -b main
git config user.name "Demo User"
git config user.email "demo@example.com"
printf 'status: draft\n' > notes.txt
git add notes.txt && git commit -m "Add project status" && git tag base
git switch -c feature/health-check
printf 'health check: enabled\n' > health.txt
git add health.txt && git commit -m "Add health check"
git switch main
printf 'status: reviewed\n' > notes.txt
git add notes.txt && git commit -m "Record reviewed status" && git tag docs-change
git switch feature/health-check && git rebase main
git switch -c maintenance base && git cherry-pick feature/health-check
git switch main && git revert --no-edit docs-change
cat notes.txt


The final file reads `status: draft`; the original change remains in history and the revert is a new commit.

???
The feature changes a separate file from the update on main, so the rebase should complete without a conflict. The maintenance branch receives the health-check change, while the revert on main records an undo instead of hiding the reviewed-status commit.
```

---

<!-- layout: statement -->
# Conflicts are a pause, not a lost commit

**When rebase or cherry-pick pauses:**
1. Read the conflict markers and understand both sides.
2. Edit the file to the intended result and stage the resolution.
3. Inspect staged changes with `git diff --cached` before continuing.
4. Continue, or abort the rebase/cherry-pick if you are unsure.

Revert can conflict too; inspect and test its result. Before an operation, check your current branch and worktree with `git status --short --branch`.

???
Git pauses when it cannot safely decide how to combine changes. Review the result rather than assuming a patch is correct simply because it applied, and ask for help or abort if you do not understand the resolution.

---

<!-- layout: statement -->
# Choose a workflow your team understands

- Short-lived feature branches and reviewed pull requests are a common approach.
- Merge records an integration point; squash puts a contribution into one commit; rebase replays commits into a linear sequence.
- Rebase private work when useful, but coordinate before rewriting published commits others may use.
- Prefer a corrective commit—often revert—over moving a shared default or release branch backward.
- Use cherry-pick for deliberate, limited backports; communicate what you changed.

???
Teams may choose different integration methods based on review needs, release practices, and repository settings. The important part is to agree on the policy and communicate before rewriting history that teammates may rely on.

---

<!-- layout: statement -->
# Avoid surprises; practise in a disposable repository

**Common mistakes to avoid**
- Rebasing shared commits without warning, or using reset to undo a shared change.
- Cherry-picking a patch without checking its dependencies.
- Running `git reset --hard` before checking and saving valuable work.
- Treating reflog as a remote backup, or forgetting which branch is checked out.

**Practise:** rebase a feature branch, cherry-pick one commit, revert a test commit, try `git reset --mixed HEAD^`, then inspect reflog and create a rescue branch.

???
Use a disposable repository for these exercises, and avoid hard reset while practising. For each operation, note which branch moved, whether Git created a commit, and what happened to the original commit.

---

<!-- layout: recap -->
# A safer decision rule

- **Rebase** replays commits on a new base and changes their identities.
- **Cherry-pick** applies selected changes to the current branch.
- **Revert** adds a commit that undoes an earlier change.
- **Reflog** helps find recent local reference positions; **reset** moves the current branch pointer.

Before acting: check the branch and worktree, protect valuable work, and follow team policy. When unsure, preserve a commit with a rescue branch before deciding what to do next.

???
These commands are easier to use safely when you think about the graph, not just the command name. On a team, prefer the least surprising option and explain changes that affect shared history.
