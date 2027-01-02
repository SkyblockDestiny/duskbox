#!/usr/bin/env bash
# What the "Send an update" button on GitHub runs: checks that main may go out, and puts it on the releases page with what is new.
#   bash tools/send-update.sh notes [OLD VERSION]   only shows what people would read
set -Eeuo pipefail
cd "$(dirname "$0")/.."
die() { echo "::error::$*"; exit 1; }
new_lines() {   # of the changelog, compared with the version before
  local before=""
  [ -z "${1:-}" ] || before=$(git show "$1:CHANGELOG.md" 2>/dev/null || true)
  grep '^- ' CHANGELOG.md | grep -vxF -f <(grep '^- ' <<<"$before" || echo "no such line") || true
}
if [ "${1:-}" = notes ]; then new_lines "${2:-}"; exit; fi

[ "$GITHUB_REF" = refs/heads/main ] || die "Only main can be sent out. Choose main next to the button."
passed=$(gh api "repos/$GITHUB_REPOSITORY/actions/workflows/check.yml/runs?branch=main&event=push&status=success&head_sha=$GITHUB_SHA" --jq .total_count)
[ "$passed" -gt 0 ] || die "The checks of this version haven't all passed yet. Wait until they are green, then try again."
last=$(gh api "repos/$GITHUB_REPOSITORY/releases?per_page=50" --jq '[.[] | select(.tag_name | test("^v[0-9]{4}[.]"))] | sort_by(.created_at) | last | .tag_name // ""')
[ -z "$last" ] || [ "$(git rev-parse "$last^{commit}")" != "$GITHUB_SHA" ] || die "This version was sent out already."
notes=$(new_lines "$last")
[ -n "$notes" ] || die "Write what is new in CHANGELOG.md first, as lines that start with a dash. That is what people read on their TV."
tag="v$(date -u +%Y.%m.%d)" n=1
while git rev-parse -q --verify "refs/tags/$tag" >/dev/null; do n=$((n + 1)); tag="v$(date -u +%Y.%m.%d).$n"; done
printf '%s\n' "$notes" > /tmp/notes.md
gh release create "$tag" --repo "$GITHUB_REPOSITORY" --target "$GITHUB_SHA" --title "Duskbox $(date -u +'%d %B %Y')" --notes-file /tmp/notes.md --latest=false
echo "Sent as $tag. Each TV notices within about 15 minutes."
