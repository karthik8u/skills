---
name: pr-walkthrough
description: Talk a pull request through in two voices, as a page with audio, a synced transcript and screenshots.
argument-hint: "[pull request number]"
disable-model-invocation: true
context: fork
agent: general-purpose
model: sonnet
---

# PR walkthrough

Two voices talk a pull request through: the **author** (you) explains the change, and a **reviewer** asks what the maintainer would ask. A voice model on this machine speaks the conversation, and a page plays it with a synced transcript and screenshots.

Spend your effort on the conversation. `scripts/build` does the rest: screenshots, voices, audio and the page.

The skill's own files are in `~/.agents/skills/pr-walkthrough/`. Every other path below is relative to the root of the repository the pull request belongs to.

## 1. Read the pull request

Pull request: `$ARGUMENTS`

The line above holds the pull request's number when your agent fills it in, as Claude Code does. When it holds no number, use the number in the request you were given, and without one, the current branch's pull request (`gh pr view --json number`).

```bash
gh pr view <n> --json number,title,url,body,headRefName,additions,deletions,changedFiles
gh pr view <n> --json commits --jq '.commits[].messageHeadline'
git branch --show-current
```

Work from the description and the commit subjects. Open a source file only to confirm a fact the conversation will state.

Screenshots show the code that is checked out. When the current branch is not the pull request's `headRefName`, plan no screenshots and say so in your report; leave the checkout as it is.

Done when you can name every change a person would notice, what is left, and how the change was verified.

## 2. Write the script

Write `.agents/.cache/walkthroughs/pr-<n>/script.json` in the shape of `~/.agents/skills/pr-walkthrough/example.json` (the build keeps that folder out of Git):

- `pr`, `url` and `subject` (the pull request's title) come from step 1.
- `name` is the page's name: a short noun phrase such as "Board reordering walkthrough".
- `lede` is one sentence on what the walkthrough covers. Leave the length out; the page shows it.
- `author` is your own name as the transcript shows it, for example Claude or Codex.
- `pronunciations` is optional: it maps a word to how it is said.
- `chapters` each have a `title`, optional `shots` and `lines`. A line is `[role, text]` or `[role, text, spoken]`, where `role` is `author` or `reviewer`.
- `screenshots` defines each shot a chapter lists, by name. A shot has:
  - a `path` in the app (find its routes and sample data in the code);
  - either `size` (`[width, height]`) or a Playwright `device` such as `"Pixel 7"`;
  - optional `steps`;
  - `alt`, and an optional `caption`.
- A step is one of these:
  - `click` or `hover` on a target;
  - `press` with a key;
  - `wait` with milliseconds;
  - `drag` on a target, with `by` (`[dx, dy]`) and `hold: true` to capture mid-drag.

  A target is a CSS or Playwright selector, `{"role", "name"}`, `{"label"}` or `{"text"}`.

Write the conversation to be heard:

- **Voice and roles:** the author speaks in the first person. The reviewer asks short, concrete questions. Refer to other people by their role, such as the maintainer or review.
- **Spoken language:** use plain spoken sentences, with no file paths, code names or markdown. When the written form reads badly aloud, add the `spoken` form as the line's third item. Timecodes such as 0:17 and the words in the skill's `pronunciations.json` are handled for you. A word of this project that a voice would misread, such as a product name with an unusual spelling, goes in the script's `pronunciations`.
- **Length follows the change:**
  - two or three chapters for a small pull request;
  - up to nine for a large one.

  Plan on about 170 spoken words a minute.
- **Order:**
  1. what the change does;
  2. each area a reviewer will meet;
  3. what is left;
  4. how it was tested;
  5. where to start reviewing.
- **Screenshots:** only for visible changes, at most two per chapter.
- **Facts:** every claim comes from the description, a commit or code you read. Report test results only as the description states them.

Done when every chapter has lines and every shot a chapter lists is defined.

## 3. Build

```bash
~/.agents/skills/pr-walkthrough/scripts/build .agents/.cache/walkthroughs/pr-<n>/script.json
```

Give the command a ten-minute timeout: speaking takes about as long as the walkthrough runs.

The build does everything else:

- It serves a production build for the screenshots on port 3200, made with the repository's `build` and `start` package scripts. An app that is started another way must already be running the branch: pass `--base-url <url>`.
- It speaks the script with Breeze TTS 2 when this machine has it, and with Piper otherwise, downloading any missing Piper voice.
- It writes `index.html`, `artifact.html`, `walkthrough.mp3` and `shots/` beside the script.

**If it stops:**

- On a missing dependency, run `~/.agents/skills/pr-walkthrough/setup.sh`, which installs it, then build again.
- On a failed screenshot, fix that shot's steps.

Done when it prints `Built`.

## 4. Share

- **With a tool that publishes HTML pages** (in Claude Code, the Artifact tool): publish `artifact.html`, the page without its document wrapper, with the files the build listed beside it. Use the icon `headphones`.
- **Otherwise:** give the path to `index.html`. It plays when opened in a browser.

Leave the pull request itself as it is.

Report the link or path, the length, and the chapter titles.
