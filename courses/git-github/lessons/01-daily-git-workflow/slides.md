<!-- layout: title -->
# Daily Git Workflow
## Make intentional changes, one inspectable step at a time

<!-- notes -->
We will build a local workflow that works whether you use a terminal or a graphical client. The goal is not to memorize commands but to understand what each operation changes.

???
Explain the key idea on this slide and how it connects to the lesson. Use the example to check the learner's understanding.

---

<!-- layout: statement -->
# The four useful places
- Working tree: files you edit
- Index: proposed next snapshot
- Commit history: recorded snapshots
- `HEAD`: current commit or branch position

<!-- notes -->
Git separates your edits from the version prepared for a commit. That separation is useful because you can review and select changes before recording them.

???
Explain the key idea on this slide and how it connects to the lesson. Use the example to check the learner's understanding.

---

<!-- layout: statement -->
# From edit to history
```mermaid
flowchart LR
  W[Working tree] -->|git add| I[Index]
  I -->|git commit| C[Commit]
  C --> H[History]


<!-- notes -->
`git add` copies selected current content into the index. A commit records the index, not automatically every change in the working tree.
```

???
Explain the key idea on this slide and how it connects to the lesson. Use the example to check the learner's understanding.

---

<!-- layout: statement -->
# Inspect before committing
```bash
git status
git diff
git diff --staged
git add README.md
git diff --staged
git commit -m 'Document local setup'


<!-- notes -->
The two diff commands answer different questions: what is unstaged and what is prepared for the next commit. Review the staged diff before the commit so accidental files do not enter the snapshot.
```

???
Explain the key idea on this slide and how it connects to the lesson. Use the example to check the learner's understanding.

---

<!-- layout: statement -->
# Make commits readable
- One coherent purpose per commit
- Stage paths or hunks deliberately
- Use a message that explains the change
- Check status after the commit

<!-- notes -->
A focused commit is easier to review and reason about than a collection of unrelated edits. If a file contains unrelated work, interactive staging can select only the intended hunk.

???
Explain the key idea on this slide and how it connects to the lesson. Use the example to check the learner's understanding.

---

<!-- layout: statement -->
# Branches let work diverge

<!-- notes -->
A branch is a movable name for a commit, not a separate permanent copy of the repository. A feature branch lets you record work without moving the branch you started from.

???
Explain the key idea on this slide and how it connects to the lesson. Use the example to check the learner's understanding.

---

<!-- layout: statement -->
# A merge joins history
```mermaid
gitGraph
  commit id: "base"
  branch feature
  checkout feature
  commit id: "feature work"
  checkout main
  commit id: "main work"
  merge feature


<!-- notes -->
If one side has no new commit, Git may fast-forward the current branch. If both sides advanced, Git may create a merge commit; inspect the graph rather than assuming.
```

???
Explain the key idea on this slide and how it connects to the lesson. Use the example to check the learner's understanding.

---

<!-- layout: statement -->
# Resolve conflicts deliberately
- Check `git status` for conflicted paths
- Read both versions and edit the intended result
- Remove markers, test, then stage resolved files
- Complete the merge or use `git merge --abort`

<!-- notes -->
Conflict markers identify competing text, but Git cannot decide the correct meaning for you. Staging tells Git that a path is resolved; it does not prove the resolution is correct.

???
Explain the key idea on this slide and how it connects to the lesson. Use the example to check the learner's understanding.

---

<!-- layout: statement -->
# Conflict-resolution sequence

{"type":"sequence","frames":["Inspect status","Compare both edits","Edit and test final content","Stage and complete merge"]}


<!-- notes -->
Treat the conflict as a decision point rather than a failure. Keep a copy or commit valuable pre-existing work before aborting or discarding anything.

???
Explain the key idea on this slide and how it connects to the lesson. Use the example to check the learner's understanding.

---

<!-- layout: statement -->
# Quick check
What does `git diff --staged` show?
- Working-tree changes not staged
- The proposed next commit compared with `HEAD`
- Remote changes not fetched

<!-- notes -->
The staged diff is the most direct review of the proposed commit. It compares the index with the current commit, while plain `git diff` compares the working tree with the index.

???
Explain the key idea on this slide and how it connects to the lesson. Use the example to check the learner's understanding.

---

<!-- layout: recap -->
# Recap
- Inspect status and both diffs
- Stage deliberately; commit the index
- Branches organize work; merges join histories
- Resolve conflicts by choosing and testing final content

<!-- notes -->
A safe daily workflow is a series of inspectable steps. When state is unclear, stop, run status, inspect the relevant diff, and preserve work before attempting recovery.

???
Explain the key idea on this slide and how it connects to the lesson. Use the example to check the learner's understanding.
