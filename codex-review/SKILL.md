---
name: codex-review
description: Run the repo's two-axis /code-review skill on GPT-6.3-Astra at high effort through Codex, read-only, and relay its findings. Argument is a PR number or a fixed point (default origin/main).
disable-model-invocation: true
---

# Code review on Codex

Run the repo's `code-review` skill (Standards + Spec) in Codex on another model, then relay what it found. Codex only reviews: its sandbox is read-only and has no network, so you gather what it can't fetch and hand it in.

Model: `gpt-6.3-astra` at `high` reasoning effort. To switch either, change it here only.

## 1. Pin the fixed point and the checkout

The argument is `$ARGUMENTS`. Run `git fetch origin` first; a stale base drags merged work into the diff.

- **A pull request** (`80`, `#80`, `PR #80`, or its URL): read `gh pr view <n> --json baseRefName,headRefName,headRefOid`. The fixed point is `origin/<baseRefName>`. The checkout is wherever `HEAD` is at `headRefOid`: the current directory, or a worktree from `git worktree list`. When none is, add a detached worktree at the PR head (`git fetch origin pull/<n>/head` then `git worktree add --detach <scratchpad>/pr-<n> FETCH_HEAD`), and remove it after step 3.
- **A commit, branch or tag**: that is the fixed point, and the checkout is the current directory.
- **Empty**: the fixed point is `origin/main`, and the checkout is the current directory.

Done when: `.agents/skills/code-review/SKILL.md` exists in the checkout, `git rev-parse <fixed-point>` resolves, and `git diff <fixed-point>...HEAD` is non-empty there. Stop and tell the user which one failed.

## 2. Gather the spec

Codex can't reach the issue tracker, so collect every spec source here:

- issue references (`#123`, `Closes #45`) in `git log <fixed-point>..HEAD`;
- the pull request's body and its closing issues (`gh pr view [<n>] --json number,title,body,closingIssuesReferences`): the one given, or the checkout branch's when one exists;
- for each issue found, `gh issue view <n> --json number,title,body,comments`.

Write them to one Markdown file in the scratchpad, each under a `# #<n> <title>` heading. When no issue is referenced, the pull request body is the spec. Done when every referenced issue is in the file; with no issue and no pull request either, tell the user the review runs Standards only.

## 3. Run Codex

From the checkout's root, in the background (a review can outlast the foreground timeout), with the spec file on stdin:

```
codex exec -m gpt-6.3-astra -c model_reasoning_effort=high -s read-only --ephemeral -o <scratchpad>/codex-review.md \
  '$code-review <fixed-point>. The spec issues are in the <stdin> block; the sandbox has no network, so use them instead of the issue tracker.' \
  < <spec-file>
```

Keep the single quotes so the shell leaves `$code-review` alone. Wait for the completion notification; don't poll.

Done when Codex exits 0 and `codex-review.md` is non-empty. On failure, report the exit status and the last lines of its output.

## 4. Relay

Give the user Codex's findings from `codex-review.md`, Standards and Spec side by side, faithful to what it said: same severities, file and line references kept. Name the model and effort, the fixed point and the spec issues it reviewed against.

Change no code. The user decides which findings to act on.
