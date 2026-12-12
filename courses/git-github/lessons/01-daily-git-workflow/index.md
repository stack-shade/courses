---
title: "Daily Git Workflow"
slug: "01-daily-git-workflow"
number: 1
module: "daily-git-workflow"
summary: "Learn how Git tracks repository history and use a careful stage, commit, branch, merge, and conflict-resolution workflow."
objectives:
  - "Explain the relationship between a repository, working tree, index, and commit history"
  - "Inspect and stage changes deliberately before creating readable commits"
  - "Create and merge branches, then resolve a basic content conflict safely"
prerequisites: []
estimatedMinutes: 75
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

Version control is a record of intentional changes, not just a button that saves files. A good daily workflow lets you answer practical questions: What have I changed? Which parts belong together? What did I mean to do? Can I safely combine my work with someone else’s? Git gives you the tools to answer those questions, but the quality of the result depends on inspecting state and making deliberate choices.

This lesson uses command-line Git because its concepts apply in graphical clients too. A GUI may label the same operations Stage, Commit, Branch, or Merge. Knowing what those operations mean makes it easier to use any tool and to recover when the display is confusing.

You will work locally. No GitHub account or network connection is needed. A Git repository can exist entirely on one computer: it contains a database of commits and metadata, while your working tree contains the files you edit.

## Mental model

Think of Git as three places plus a pointer to history. The working tree is the checked-out files you can edit. The index, also called the staging area, is the proposed content of the next commit. The repository stores commits and related objects. `HEAD` identifies the commit or branch you currently have checked out. A branch is a movable name for a line of commits, not a separate copy of every file.

mermaid
graph LR
  H[HEAD and current commit] --> I[Index: proposed snapshot]
  I --> W[Working tree: editable files]
  H --> R[Repository history]


The arrows are a useful mental picture, not a literal one-way transfer. `git add` copies the current content of selected paths from the working tree into the index. Editing a file after staging it makes the working-tree version differ from the staged version. `git commit` records the index as a new snapshot. It does not automatically include every changed file.

A commit usually has a parent commit, author and committer metadata, a message, and a snapshot. Git snapshots tracked content; it does not store a list of keystrokes. An unchanged file can be represented by reusing existing stored content. The important everyday consequence is that a commit should describe a coherent change, not merely mark the end of a work session.

`git status` is your regular state check. It reports the current branch and differences between the working tree, index, and the current commit. It is safe to run often. `git diff` compares working-tree changes with the index; `git diff --staged` compares the index with the current commit. These are different questions, so use both when you need to know exactly what a commit will contain.

mermaid
flowchart TD
  A[Edit files] --> B[Inspect status and diffs]
  B --> C[Stage selected changes]
  C --> D[Inspect staged diff]
  D --> E[Commit the index]
  E --> F[Check status and history]


A StackShade animation shows the same sequence as state changes rather than commands:


{"type":"sequence","frames":["Working tree has edits","Selected paths enter the index","Review the staged snapshot","Commit records the index"]}

## Inspect, stage, and commit

Start by checking whether the current directory is already a repository. `git status` will say if it is not. To create a practice repository, use `git init`; this creates repository metadata in the current directory. It does not create a remote or upload files. To copy an existing repository, use `git clone URL`, which creates a local repository and checks out its default branch.

Use status before and after meaningful operations. A typical status can show modified tracked files, untracked files, and staged changes. Untracked means Git is not yet tracking that path. Git does not include untracked files in a commit until they are added. Files matched by ignore rules may not appear as ordinary untracked files; inspect `.gitignore` if an expected file is absent.

Stage narrowly when practical. `git add README.md` stages that file’s current contents. `git add src/` stages eligible changes under that path. `git add -p` interactively offers change hunks, allowing part of a file to be staged. This is useful when one file contains two unrelated changes, but read each hunk carefully. Staging is reversible: `git restore --staged path` removes a path from the index while leaving its working-tree edits alone. It does not erase the edits.

Before committing, inspect both layers. `git diff` shows unstaged changes; `git diff --staged` shows what the next commit would record. The latter is the essential pre-commit review. If it contains generated files, credentials, debug output, or an unrelated change, unstage or edit before continuing. Do not assume a successful `git add .` staged only what you intended: it stages eligible changes below the current directory.

A useful commit message says what the commit changes. For example, `Document local setup steps` is more informative than `updates`. The subject is usually short and action-oriented; add a body when the reason or constraint is not obvious from the code. A commit is not a substitute for a pull request description: the commit explains one unit of history, while a pull request explains a proposed integration.

The following commands are runnable in an existing repository. They do not publish anything:

sh
git status --short
git diff
git diff --staged
git add README.md
git diff --staged
git commit -m 'Document local setup steps'
git status


The `--short` option makes status compact, not less accurate. If commit creation fails because identity is not configured, configure a name and email for this repository with `git config user.name 'Your Name'` and `git config user.email 'you@example.com'`, then retry. These settings identify commit metadata; they do not authenticate you to a hosting service.

## Branches and merges

A branch lets you develop a line of work without moving the branch you started from. Create and switch to a branch with `git switch -c add-setup-guide`. The new branch begins at the current commit and becomes the checked-out branch. `git branch --list` lists local branches; `git branch --show-current` prints the current one. A branch name is a label for a commit that moves forward when you make commits on it.

Switching branches changes the checked-out files to match the target commit, subject to Git’s safeguards around local edits. If Git cannot switch without overwriting work, it stops and asks you to resolve the situation. Do not respond by deleting files blindly. Inspect `git status`, then commit, stash, or otherwise preserve the edits before switching. A stash is a temporary local holding area, not a replacement for a meaningful commit or backup.

A merge combines histories. If the current branch can simply move forward to include the other branch, Git may perform a fast-forward: the branch pointer advances and no merge commit is needed. If both branches have new commits, Git may create a merge commit with both histories as parents. The exact result depends on the graph and options. Inspect history with `git log --oneline --graph --decorate --all` rather than assuming every merge creates a special commit.

A basic flow is to create a feature branch, commit a focused change, switch back to the integration branch, and merge the feature branch. The branch is not automatically deleted by merging. Keep it until you have checked the result; delete it later with `git branch -d branch-name` after it has been merged. Git refuses ordinary deletion if it believes the branch has unmerged work. `-D` bypasses that safety check and should not be the first response to an error.

mermaid
 gitGraph
   commit id: "base"
   branch guide
   checkout guide
   commit id: "draft guide"
   checkout main
   commit id: "update index"
   merge guide


The diagram shows two branches diverging and then joining. Branch names differ by repository; some repositories use `main`, some use another default name. Check with `git branch --show-current` instead of assuming.

## Understand and resolve conflicts

A merge conflict occurs when Git cannot combine overlapping changes automatically. It is a request for a human decision, not a sign that Git has lost the repository. A conflict commonly appears when two branches change the same lines, but conflicts can also arise from file renames, deletion versus modification, or other competing changes.

After a merge reports conflicts, run `git status`. It lists paths needing attention. Open each file and find markers like `<<<<<<<`, `=======`, and `>>>>>>>`. The text above the separator is one side and the text below it is the other side; marker labels identify the sides involved. Choose the intended final content, which might retain one side, combine both, or rewrite the section. Remove every conflict marker. Do not simply accept one side everywhere without understanding the change.

Then inspect the resolved file, run relevant tests, and stage it with `git add path`. Staging a conflicted path tells Git that you have resolved that path; it does not verify that your resolution is correct. Once every conflicted path is staged, complete the merge with `git commit` if Git has not already created the merge commit. The default message may be prefilled. If you decide the merge should not proceed, `git merge --abort` attempts to return to the pre-merge state. It is safest when you had no uncommitted work before starting; preserve and inspect pre-existing edits first.

A conflict-resolution flow is:

mermaid
flowchart TD
  A[Merge reports conflict] --> B[Run git status]
  B --> C[Read both sides in each file]
  C --> D[Edit final intended content]
  D --> E[Remove markers and test]
  E --> F[Stage resolved paths]
  F --> G[Complete merge or abort]

## Worked example

Create a fresh practice repository so the example does not alter project work. Run these commands in a new directory:

sh
mkdir git-daily-practice
cd git-daily-practice
git init -b main
printf 'Project notes\n' > README.md
git status --short
git add README.md
git diff --staged
git commit -m 'Add project notes'
git switch -c add-contact
printf 'Contact: team@example.test\n' >> README.md
git add README.md
git commit -m 'Add team contact'
git switch main
printf 'Status: in progress\n' >> README.md
git add README.md
git commit -m 'Record project status'
git merge add-contact


The first short status includes `?? README.md`, because the file is untracked. After `git add`, `git diff --staged` displays the added line. The first commit records it. On `add-contact`, the contact line is committed. Back on `main`, a different line is committed. The final merge may succeed automatically because the branches changed different lines. Its output will say whether it fast-forwarded or made a merge commit; do not infer which solely from the command name.

Now produce a deliberate conflict by editing the same line on both branches. On `main`, replace the first line with `Project notes for the team`, then commit. Switch to `add-contact`, replace that same first line with `Team project notes`, then commit. Switch to `main` and run `git merge add-contact`. Git should report a content conflict in `README.md` because both sides changed the same base line differently. The exact output varies by Git version, but status will identify the unmerged path.

Open `README.md` and choose a final version, for example `Team project notes for the project team`, retaining the contact and status lines as appropriate. Remove the marker lines. Then run `git diff`, verify the file, and run `git add README.md`. `git status` should show the path staged and no longer unmerged. Finish with `git commit` to record the merge resolution. Confirm with `git log --oneline --graph --decorate --all` and `git status`. The graph should show the integration and feature history joined; status should say the working tree is clean if no other changes remain.

## Trade-offs and failure modes

Small, focused commits are easier to review and to undo selectively, but splitting changes into many tiny commits can make a story hard to follow. A useful boundary is a change that has one purpose and can be explained in a sentence. Stage by file or hunk when necessary, and remember that the index is a snapshot prepared for one commit, not a permanent holding area.

Merging preserves the two lines of history and is often a clear collaboration record. A fast-forward keeps history linear when there is no divergence. Neither shape is universally best; team conventions and review tooling matter. Do not rewrite shared history merely to make a graph look tidy. If a merge is underway and the result is uncertain, stop and inspect `git status` and the conflict files before proceeding. `git merge --abort` is a supported escape for an in-progress merge, but it is not a general undo command for arbitrary edits.

Before any command that could discard work, inspect the current branch, status, and relevant diffs. If the work matters, make a safety copy or a temporary commit first. Git protects many common cases, but it cannot infer which uncommitted edits you value.

A second animation summarizes conflict handling:


{"type":"flow","frames":["Git identifies overlapping edits","You inspect the competing versions","You write and test the intended result","You stage the resolution and complete the merge"]}

## Common mistakes

- **Confusing staged and unstaged changes:** `git diff` alone does not show the complete next commit. Also run `git diff --staged`.
- **Using `git add .` without checking location:** it may stage unrelated eligible files below the current directory. Review status and staged diff.
- **Thinking `git add` saves a commit:** it changes the index only. The history changes when a commit succeeds.
- **Leaving conflict markers in a file:** search for marker strings and inspect the complete file before staging.
- **Assuming a branch is a copy:** switching branches changes the checked-out view; the branch is a movable name pointing to history.
- **Using `git reset --hard` to clear a confusing state:** that can discard tracked working-tree and index changes. Learn recovery options before considering it.

## In an interview

You may be asked to explain how a file moves from an edit to a commit. A clear answer is: I inspect the working tree, stage the intended paths or hunks into the index, review the staged diff, and commit that snapshot with a message describing the change. If asked how you handle a conflict, describe inspecting both versions, editing the intended result, testing it, staging the resolved paths, and completing or aborting the merge deliberately.

A useful follow-up is the difference between merge and conflict resolution. A merge combines branch histories; a conflict is an unresolved part of that operation. Staging a conflicted file marks it resolved from Git’s perspective, but tests and review are still needed to establish that the content is correct. Explain that `git status` and the diffs are inspection tools, not merely cleanup checks.

## Practice

1. In a disposable repository, create two branches that edit different lines. Merge them and describe whether the operation fast-forwarded or created a merge commit. Use the graph log as evidence.
2. Create a conflict by changing the same line differently on both branches. Resolve it by combining the information, run `git diff`, and verify no marker remains before staging.
3. Make two unrelated edits in one file. Use `git add -p` to stage only one change, inspect `git diff --staged`, and commit it. Confirm the other edit remains unstaged.
4. Before each commit, write down what the staged diff contains and whether it matches the intended purpose. This develops the habit of reviewing the snapshot rather than trusting memory.

## Recap

Git’s working tree is where you edit, the index is the proposed next snapshot, and a commit records that index in history. Inspect with status and both forms of diff. Use focused commits and branches to organize work. A merge joins histories; when automatic combination is impossible, inspect each conflict, write the intended final content, test, stage, and then complete or abort. When uncertain, preserve work and inspect before taking a destructive action.

## Further reading

- [Git tutorial](https://git-scm.com/docs/gittutorial)
- [git-status](https://git-scm.com/docs/git-status)
- [git-add](https://git-scm.com/docs/git-add)
- [git-merge](https://git-scm.com/docs/git-merge)
