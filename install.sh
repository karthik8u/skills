#!/usr/bin/env bash
# Install these skills on this machine, along with the skills from other people listed below.
#
#   git clone https://github.com/karthik8u/skills ~/.agents/skills && ~/.agents/skills/install.sh
#
# Each skill here is linked to this folder, not copied, so `git pull` updates it.
# A skill that needs more than its files has a setup.sh, which this runs.
# Run it again at any time; it leaves what is already in place alone.
set -euo pipefail

repo=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
shared=$HOME/.agents/skills # read by Codex, OpenCode, Pi and other agents
claude=$HOME/.claude/skills # read by Claude Code

# Skills from other people, each as "<GitHub repository> <skill>".
others=(
  "vercel-labs/skills find-skills"
  "modem-dev/hunk hunk-review"
)

skipped=0
link() {
  local target=$1 path=$2
  [[ $path -ef $target ]] && return
  if [[ -e $path && ! -L $path ]]; then
    echo "Skipped $path: a folder is already there. Move it away and run this again." >&2
    skipped=1
    return
  fi
  ln -sfn "$target" "$path"
  echo "Linked $path"
}

mkdir -p "$shared" "$claude"
for skill in "$repo"/*/SKILL.md; do
  name=$(basename "$(dirname "$skill")")
  link "$repo/$name" "$shared/$name"
  link "$shared/$name" "$claude/$name"
done

for setup in "$repo"/*/setup.sh; do
  [[ -x $setup ]] || continue
  name=$(basename "$(dirname "$setup")")
  echo "Setting up $name"
  if ! "$setup"; then
    echo "$name: its setup did not finish. Fix what it reported, then run $setup" >&2
    skipped=1
  fi
done

if ! command -v npx >/dev/null; then
  echo "Node.js (npx) is needed to install the skills from other people." >&2
  exit 1
fi
for other in "${others[@]}"; do
  read -r source name <<<"$other"
  # "codex" stands for every agent that reads ~/.agents/skills; Claude Code gets a link to that copy.
  # The installer reads its input, which would swallow the rest of a script piped into a shell.
  npx --yes skills add "$source" --global --skill "$name" --agent claude-code codex --yes </dev/null
done

command -v hunk >/dev/null ||
  echo "hunk-review needs the hunk command: https://hunk.dev/docs/start/install/"

exit "$skipped"
