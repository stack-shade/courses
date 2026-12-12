---
title: "Beyond the Basics: Rebase, Cherry-Pick, Revert, and Recovery"
slug: "03-beyond-the-basics"
number: 3
module: "beyond-the-basics"
summary: "Learn how to reshape or undo Git history, recover safely with reflog and reset, and choose a workflow that fits your team."
objectives:
  - "Explain the difference between rebase, cherry-pick, and revert."
  - "Use reflog and reset to recover or adjust local history safely."
  - "Choose an integration approach for a team and recognize when not to rewrite history."
prerequisites: []
estimatedMinutes: 18
status: "draft"
sources:
  - title: "Pro Git Book"
    url: "https://git-scm.com/book/en/v2"
  - title: "Git Reference"
    url: "https://git-scm.com/docs"
  - title: "GitHub Docs: About pull requests"
    url: "https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/proposing-changes-to-your-work-with-pull-requests/about-pull-requests"
---


## Why this matters

You finish a feature, but the default branch has moved on. Your branch now needs the latest changes. Or a useful fix is buried in a branch that should not be merged. Or you committed the wrong version of a file and want to undo it without pretending the commit never happened.

These are ordinary situations, but the commands that address them affect history in different ways. Rebase changes how commits are arranged. Cherry-pick applies selected changes elsewhere. Revert adds a new commit that undoes an earlier one. Reset moves a branch pointer, while reflog can help you find where that pointer used to be.

The practical problem is choosing the least surprising tool. A command may be easy to run and still make collaboration harder if it rewrites commits other people already use. This lesson builds a mental model first, then practices the commands in a small repository.

## Mental model

A branch is a movable name for a commit. A commit points to its parent, so history is a graph. Most day-to-day operations either add commits to that graph or move a branch name. The distinction matters: moving a name does not necessarily delete the commit it used to point to, and adding a new commit does not erase the old one.

```mermaid
flowchart LR
  A[Rebase cherrypick and revert] --> B
  B[Recover with reflog and reset] --> C
  C[Choose a team workflow]
```

In this picture, `main` and `feature` have diverged. Rebase can replay C after B. Cherry-pick can apply C’s change onto another branch. Revert can add a new commit that reverses B’s change. Reset can move a branch name to an earlier commit. These operations are not interchangeable.

Commit IDs identify the complete commit, including its parent relationship. When a commit is replayed on a different parent, Git creates a different commit ID even if the file changes look the same. That is why rebase is described as rewriting history: the old commit and the replayed commit are distinct objects.

The next animation reduces that distinction to two states:

```json
{
  "type": "stackshade-animation",
  "frames": [
    {
      "title": "Before rebase",
      "commits": [
        {"id": "A", "parent": null},
        {"id": "B", "parent": "A", "branch": "main"},
        {"id": "C", "parent": "A", "branch": "feature"}
      ]
    },
    {
      "title": "After rebase",
      "commits": [
        {"id": "A", "parent": null},
        {"id": "B", "parent": "A", "branch": "main"},
        {"id": "C-prime", "parent": "B", "branch": "feature"}
      ]
    }
  ]
}
```

## Rebase, cherry-pick, and revert

**Rebase** takes commits from your branch and replays them on a new base. A common command, run while on your feature branch, is:

```bash
git rebase main
```

Git attempts to apply each branch commit in order. If a change applies cleanly, the replay continues. If the same lines have changed incompatibly, Git pauses for a conflict. Resolve the files, stage the resolutions with `git add`, and run `git rebase --continue`. To abandon the in-progress rebase and return to its starting state, use `git rebase --abort`.

Rebase is useful for a focused, private branch that needs to incorporate newer work before review. It can make the resulting history linear. But the replayed commits have new identities. If teammates have based work on the old commits, they may need to reconcile their branches. Do not casually rebase commits that a team treats as shared history.

**Cherry-pick** applies the change introduced by one or more commits to your current branch and records new commit(s). For example:

```bash
git cherry-pick <commit-id>
```

This is useful when a specific fix is needed on a maintenance branch but the rest of its original feature branch is not ready. It does not move the original commit; it applies the change on the current branch. If you cherry-pick a public commit, `git cherry-pick -x <commit-id>` adds a note naming the source commit to the new commit message.

A cherry-pick can conflict. Git pauses; resolve the files, stage them, and run `git cherry-pick --continue`. Use `git cherry-pick --abort` to stop and return to the state before the pick. Do not assume that a change is safe to cherry-pick simply because its patch applies: it may depend on other commits or code that is absent from the target branch.

**Revert** records a new commit whose change reverses an earlier commit:

```bash
git revert <commit-id>
```

The earlier commit remains in history. That makes revert a natural choice for undoing a change on a shared branch: teammates can pull the new commit rather than having to adapt to a rewritten branch. Revert may itself conflict, so inspect and test the result. Reverting a merge commit requires choosing a mainline parent with `-m`; that choice affects what change is reversed, so inspect the merge before proceeding.

This diagram shows why cherry-pick and revert should not be treated as synonyms:

```mermaid
flowchart LR
  A[Rebase cherrypick and revert] --> B
  B[Recover with reflog and reset] --> C
  C[Choose a team workflow]
```

The animation summarizes the different outcomes:

```json
{
  "type": "stackshade-animation",
  "frames": [
    {
      "title": "Revert",
      "branch": "main",
      "history": ["A", "B: add change", "C: undo change"]
    },
    {
      "title": "Cherry-pick",
      "branch": "maintenance",
      "history": ["A", "D: apply selected change"]
    }
  ]
}
```

## Recover with reflog and reset

`git reflog` records recent movements of local references, including where `HEAD` pointed as you switched branches or moved a branch. It can help when you have lost track of a commit after a reset or rebase:

```bash
git reflog
```

The output includes reference positions such as `HEAD@{0}` and commit IDs. These entries are local records, not a remote backup or a permanent archive. They can expire, and they do not normally recover uncommitted file contents. If you find a commit you want to preserve, create a branch at its ID before making further changes:

```bash
git branch rescue <commit-id>
```

A branch is a convenient name for that commit. You can inspect it, compare it with your current work, and decide what to do next.

`git reset` moves the current branch pointer. Its three common modes differ in what they do to the index and working tree:

| Command | Branch pointer | Index | Working tree |
|---|---|---|---|
| `git reset --soft <commit>` | Moves | Kept as-is | Kept as-is |
| `git reset --mixed <commit>` | Moves | Updated | Kept as-is |
| `git reset --hard <commit>` | Moves | Updated | Updated to match |

With no mode specified, reset uses `--mixed`. For example, `git reset --mixed HEAD^` moves the current branch back one commit and leaves the change in your working tree, unstaged. This is useful for reworking a recent local commit. It is not suitable for undoing a commit that others already rely on; use revert for that shared-history case.

`--hard` is intentionally destructive to tracked working-tree changes that differ from the target. It can also remove untracked files or directories that obstruct writing tracked files. Check `git status` and save anything valuable before using it. The path form of reset, such as `git reset -- <path>`, changes what is staged for a path; it is different from moving the branch pointer.

This recovery map emphasizes a safe first move: find the commit, then preserve it before deciding how to proceed.

```mermaid
flowchart TD
   A[Notice a commit is missing] --> B[Run git reflog]
   B --> C[Identify the desired commit]
   C --> D[Create a rescue branch at its ID]
   D --> E[Inspect and compare]
   E --> F{Choose next action}
   F -->|Keep work| G[Continue from rescue branch]
   F -->|Undo shared change| H[Use git revert]
```

## Choose a team workflow

There is no single branch workflow that suits every team. Agree on the team’s conventions and follow the repository’s contribution guidance. What matters is that everyone understands when history is rewritten and how changes reach the shared branch.

A simple approach is to do work on short-lived feature branches and integrate reviewed changes with a pull request. Teams may use a merge commit, squash the branch into one commit, or rebase before merging. Each choice presents history differently. A merge commit records the integration point; squashing gives the shared branch a single commit for the contribution; rebasing creates a linear sequence of replayed commits. These choices can depend on review needs, release practices, and repository settings.

For a private branch, rebasing onto the latest default branch can be a tidy way to prepare for review. Once others have based work on your published commits, coordinate before rewriting them. On a shared default or release branch, prefer a new corrective commit—often a revert—over moving the branch backward. Use cherry-pick for deliberate, limited backports, and record the source commit when useful.

Whatever the policy, communicate what you did. A short note such as “rebased my unpublished branch onto main” or “cherry-picked the fix into the maintenance branch” helps teammates understand why commit IDs differ or why similar changes appear in more than one branch.

## Worked example

This example creates three branches to demonstrate a rebase, a cherry-pick, and a revert. It assumes a Git version that supports `git init -b`. Run it in a new directory; the commands set a local author name and email for this repository only.

```bash
mkdir git-beyond-demo
cd git-beyond-demo
git init -b main
git config user.name "Demo User"
git config user.email "demo@example.com"

printf 'status: draft\n' > notes.txt
git add notes.txt
git commit -m "Add project status"
git tag base

git switch -c feature/health-check
printf 'health check: enabled\n' > health.txt
git add health.txt
git commit -m "Add health check"

git switch main
printf 'status: reviewed\n' > notes.txt
git add notes.txt
git commit -m "Record reviewed status"
git tag docs-change

git switch feature/health-check
git rebase main
```

The feature branch began at `base`, then `main` received a change to `notes.txt` while the feature added a separate file. Because these changes do not overlap, the rebase should complete without a conflict. The feature commit is now replayed after the `main` commit. Its commit ID is different from the original.

Next, make a maintenance branch at the original base and apply just the feature commit:

```bash
git switch -c maintenance base
git cherry-pick feature/health-check
```

The maintenance branch receives the health-check change without receiving the reviewed-status update. The cherry-pick creates a commit on `maintenance`; it does not move or remove the commit on the feature branch.

Now undo the reviewed-status commit on `main` with a new commit:

```bash
git switch main
git revert --no-edit docs-change
```

`--no-edit` accepts Git’s generated revert message. Check the result:

```bash
git status --short --branch
```

Expected output:

```text

### main

```

No short-status lines follow the branch line, so the working tree and index are clean. The file content is back to its original value:

```bash
cat notes.txt
```

Expected output:

```text
status: draft
```

And the latest commit describes the undo rather than hiding the original change:

```bash
git log -1 --format=%s
```

Expected output:

```text
Revert "Record reviewed status"
```

Commit IDs and some informational messages vary between runs. The branch names and commit subjects in this example are fixed by the commands.

## Trade-offs and failure modes

These commands solve different problems. Rebase is for replaying a sequence of commits on a new base; it changes commit identities. Cherry-pick is for applying selected commits to the current branch; repeated picks can produce related changes in more than one history. Revert is for recording an undo while preserving the original history. Reset is for moving a local branch pointer, with different effects on staged and unstaged changes.

Conflicts do not mean Git has lost your work. They mean Git cannot safely decide how to combine changes. Read the conflict markers, understand both sides, edit the file into the intended result, and stage it. Before continuing, inspect the staged changes with `git diff --cached`. If you are unsure, abort the operation and ask for help rather than committing a resolution you do not understand.

Recovery also has limits. Reflog can locate recent commits that are no longer named by a branch, but it is local and not a substitute for regular commits or backups. Reset cannot restore content that was never committed simply because an old commit appears in reflog. When in doubt, make a rescue branch or copy important files before attempting cleanup.

## Common mistakes

- **Rebasing a branch people already use without warning.** Their copies still refer to the old commits. Coordinate first, or avoid rewriting that shared history.
- **Using reset to undo a shared commit.** Reset changes where a branch points; it does not publish a clear corrective change. Revert is usually easier for collaborators to follow.
- **Cherry-picking a commit without its dependencies.** A patch can apply cleanly and still rely on earlier setup. Review the surrounding history and test the result.
- **Running `git reset --hard` before checking status.** Save or commit valuable changes first. The command can discard tracked edits.
- **Assuming reflog is a remote safety net.** It records local reference movement; teammates’ clones have their own reflogs.
- **Forgetting the current branch.** Check `git status --short --branch` before cherry-pick, revert, or reset. These operations act on the current checkout.

## In an interview

**How do rebase and merge differ?** Merge integrates histories and can record a merge commit. Rebase replays commits on a new base, producing new commit identities. Rebase can make a branch’s history linear, but rewriting shared commits can disrupt collaborators.

**How would you undo a bad commit on a shared branch?** I would usually use `git revert <commit-id>`, inspect and test the resulting change, then share the new commit. I would not move the shared branch backward without an agreed recovery plan.

**You reset a branch and cannot find a commit. What next?** I would inspect `git reflog`, identify the old commit ID, and create a rescue branch at that commit. Then I would compare the recovered work before deciding whether to restore or reapply it.

## Practice

Use a disposable repository for these exercises.

1. Create a branch with one commit, add another commit on `main`, and rebase the branch onto `main`. Use `git log --oneline --graph --all` to inspect the new shape.
2. Create a second branch at an earlier commit and cherry-pick only the feature commit onto it. Compare its files with the original branch.
3. Make a commit on a test branch and revert it. Check that the original and revert commits are both visible in the log.
4. On a test branch, create a commit and run `git reset --mixed HEAD^`. Check `git status`: the branch moved, but the file change remains unstaged. Do not use `--hard` for this exercise.
5. Inspect `git reflog`, then create a rescue branch at a recent commit ID. Confirm that the branch points to the commit with `git log -1 --oneline rescue`.

For each exercise, write down which branch moved, whether Git created a new commit, and what happened to the original commit. Those observations are more useful than memorizing a command in isolation.

## Recap

Rebase replays commits and changes their identities; use it thoughtfully, especially for private work. Cherry-pick applies selected changes to the current branch. Revert adds a commit that undoes another, which often suits shared history. Reflog can help find recently moved local references. Reset moves a branch pointer, and its mode determines what happens to the index and working tree.

Before acting, check your branch and working tree. Prefer a recoverable step, such as creating a rescue branch, when you are uncertain. On a team, agree on how branches are integrated and communicate before rewriting history others may use.

## Further reading

- [Git `rebase` reference](https://git-scm.com/docs/git-rebase)
- [Git `cherry-pick` reference](https://git-scm.com/docs/git-cherry-pick)
- [Git `revert` reference](https://git-scm.com/docs/git-revert)
- [Git `reflog` reference](https://git-scm.com/docs/git-reflog)
- [Git `reset` reference](https://git-scm.com/docs/git-reset)
