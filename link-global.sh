#!/usr/bin/env bash
# Make every command / skill / agent in this folder available globally (from any directory).
#
# Symlinks (not copies) into ~/.claude/, so edits here take effect immediately — no re-run needed
# to pick up *content* changes. Re-run this only after ADDING or DELETING a command/skill/agent.
#
#   ./link-global.sh          # link everything, prune dead links
#   ./link-global.sh --dry    # show what would change, touch nothing
#
# New commands go in .claude/commands/<name>.md   → invoked as /<name>
# New skills   go in .claude/skills/<name>/SKILL.md → invoked as /<name>
# New agents   go in .claude/agents/<name>.md
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="$HOME/.claude"
DRY=""
[[ "${1:-}" == "--dry" ]] && DRY=1

link() { # link <target> <linkname>
  local target="$1" name="$2"
  if [[ -L "$name" && "$(readlink "$name")" == "$target" ]]; then
    printf '  = %s\n' "${name#"$DEST"/}"; return
  fi
  if [[ -e "$name" && ! -L "$name" ]]; then
    printf '  ! %s exists and is NOT a symlink — skipped (move it aside first)\n' "${name#"$DEST"/}"
    return
  fi
  printf '  + %s\n' "${name#"$DEST"/}"
  [[ -n "$DRY" ]] || ln -sfn "$target" "$name"
}

printf 'Linking %s -> %s\n' "$SRC" "$DEST"
[[ -n "$DRY" ]] && printf '(dry run — nothing will change)\n'

for kind in commands agents; do
  [[ -d "$SRC/.claude/$kind" ]] || continue
  mkdir -p "$DEST/$kind"
  printf '\n%s:\n' "$kind"
  shopt -s nullglob
  for f in "$SRC/.claude/$kind"/*.md; do
    link "$f" "$DEST/$kind/$(basename "$f")"
  done
  shopt -u nullglob
done

if [[ -d "$SRC/.claude/skills" ]]; then
  mkdir -p "$DEST/skills"
  printf '\nskills:\n'
  shopt -s nullglob
  for d in "$SRC/.claude/skills"/*/; do
    link "${d%/}" "$DEST/skills/$(basename "${d%/}")"
  done
  shopt -u nullglob
fi

# Prune links that still point into this folder but whose source is gone.
printf '\npruning:\n'
pruned=0
for kind in commands skills agents; do
  [[ -d "$DEST/$kind" ]] || continue
  for l in "$DEST/$kind"/*; do
    [[ -L "$l" ]] || continue
    t="$(readlink "$l")"
    [[ "$t" == "$SRC"/* ]] || continue
    [[ -e "$t" ]] && continue
    printf '  - %s (source deleted)\n' "${l#"$DEST"/}"
    [[ -n "$DRY" ]] || rm "$l"
    pruned=1
  done
done
[[ $pruned -eq 0 ]] && printf '  (nothing to prune)\n'

printf '\nDone. Restart Claude Code to pick up added/removed items.\n'
