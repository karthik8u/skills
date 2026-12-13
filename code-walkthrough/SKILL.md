---
name: code-walkthrough
description: Publish a plain-language walkthrough of a code change as an Artifact page that follows the code in the order it runs. Use when the user asks for a code walkthrough, or for help digesting or understanding a PR, branch or diff. Argument is a PR number or a fixed point (default origin/main).
---

# Code walkthrough

Explain a change to its maintainer as one page: the story of what the code now does, told in **execution order**, in plain language, with the few lines of real code that carry each step. The reader should finish able to say what happens when, and where to look.

Change no code. A leftover or bug you notice goes in the page and your reply, for the user to decide on.

## 1. Pin the change

The argument is `$ARGUMENTS`. Run `git fetch origin` first.

- **A pull request** (`78`, `#78`, its URL): `gh pr view <n> --json baseRefName,headRefOid,title,body`. The fixed point is `origin/<baseRefName>`; read the code at the PR head (the current checkout when `HEAD` is that commit, otherwise `git show <oid>:<path>`).
- **A commit, branch or tag**: that is the fixed point, against `HEAD`.
- **Empty**: `origin/main` against `HEAD`.

Done when `git diff <fixed-point>...HEAD --stat` is non-empty. Otherwise stop and say so.

## 2. Read the change

Read the commit list, the diff stat, and the PR body when there is one. Then read **in full** every file that carries the new behaviour, and the diff of every other changed file. Excerpts come from these reads, never from memory or from an earlier walkthrough: the page describes the code as it stands now.

Done when every changed file has a home: a step in the story, the supporting-changes table, or the tests table. A file with no home is a finding (dead code, a leftover) to report.

## 3. Outline in execution order

Pick the one user action that exercises the change (an edit, a request, a command) and trace it through the code. That trace is the spine. Sections, keeping only those the change has:

1. **The big picture**: what was true before, what is true now, and the two or three ideas the design rests on.
2. **One action, start to finish**: the numbered path, one step per piece of code, each naming its file.
3. **Each side in turn** (caller then callee, client then server): the lines that matter, and why their order matters.
4. **States or outcomes**: every state the change introduces, with cause, what the user sees, what happens next.
5. **The hard cases**: races, failures, retries, conflicts, each as a concrete scenario with made-up but consistent values.
6. **Rules and limits**: what is validated or refused, with the real numbers.
7. **Supporting changes**: one table row per small change: what, where, why.
8. **Tests**: what each test file proves, and the result of the last full run only if you ran it or the conversation holds its output.
9. **Known limits**: what the change does not handle, and anything you found that the user should decide on.

## 4. Write it

- **Plain language.** Write for a smart reader who has not seen this code. Say what a thing does before naming it; introduce each code name once, beside its meaning.
- **Lead each section with the behaviour**, then show the code that produces it.
- **Excerpts are real and short**: copied from the file, trimmed to about twelve lines, the file's path above them, a muted comment on the lines that matter. Escape `<`, `>` and `&`.
- **Explain the why of an ordering or a guard** whenever removing it would break something; that is what a diff cannot tell the reader.
- **Every number is checked**: counts, limits, delays and test totals come from the code or a command you ran.
- Short sentences. No hedging, no praise of the code, no process history of how the change got here.

## 5. Build and publish

Call the Artifact tool's `quickstart` (`intent: "other"`) first, then start the page from [template.html](template.html): it carries the theme tokens, the layout and one working copy of each component. Its closing comment says when each component earns its place; delete the ones this change has no use for.

Title the page `<Feature> Walkthrough`. Write it to the scratchpad and publish it. To redo a walkthrough of the same change published earlier, publish to that artifact's URL so the link stays the same.

## 6. Report

Give the link, the sections in a short list, anything you found for the user to decide on, and whether you previewed the page.
