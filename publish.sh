#!/usr/bin/env bash
set -euo pipefail

if [ -d "/opt/homebrew/opt/ruby@3.3/bin" ]; then
  export PATH="/opt/homebrew/opt/ruby@3.3/bin:$PATH"
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$REPO_ROOT"

VAULT="/Users/namasyushetty/Documents/personale"
DRY_RUN=false
SYNC_ONLY=false
NO_PUSH=false
COMMIT_MSG="Sync Obsidian notes and update site"

usage() {
  cat <<'EOF'
Usage: ./publish.sh [options]

Sync flagged notes (`publish: true`) from your local Obsidian vault into this
Jekyll site, verify the build, and optionally commit and push to GitHub Pages.

Options:
  --vault PATH          Path to Obsidian vault (default: /Users/namasyushetty/Documents/personale)
  --dry-run             Preview sync additions/updates/removals without writing or running git
  --sync-only           Sync notes and run `bundle exec jekyll build --strict_front_matter` only
  --no-push             Sync, build, and git commit locally without running `git push`
  -m, --message MSG     Git commit message (default: "Sync Obsidian notes and update site")
  -h, --help            Show this help message
EOF
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --vault)
      if [ "$#" -lt 2 ]; then
        echo "Error: --vault requires a PATH argument." >&2
        exit 1
      fi
      VAULT="$2"
      shift 2
      ;;
    --dry-run)
      DRY_RUN=true
      shift
      ;;
    --sync-only)
      SYNC_ONLY=true
      shift
      ;;
    --no-push)
      NO_PUSH=true
      shift
      ;;
    -m|--message)
      if [ "$#" -lt 2 ]; then
        echo "Error: $1 requires a commit message argument." >&2
        exit 1
      fi
      COMMIT_MSG="$2"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Error: Unknown option '$1'." >&2
      usage >&2
      exit 1
      ;;
  esac
done

if [ "$DRY_RUN" = true ]; then
  echo "==> Running Obsidian sync dry-run (no files written, no git commands)..."
  ruby scripts/sync_obsidian.rb --vault "$VAULT" --dry-run
  exit 0
fi

echo "==> Syncing flagged notes from Obsidian vault: $VAULT"
ruby scripts/sync_obsidian.rb --vault "$VAULT"

echo "==> Building Jekyll site with strict front matter..."
bundle exec jekyll build --strict_front_matter

if [ "$SYNC_ONLY" = true ]; then
  echo "==> Sync and build complete (--sync-only; git skipped)."
  exit 0
fi

echo "==> Staging changes..."
git add -A

if ! git diff --cached --quiet; then
  echo "==> Committing changes..."
  git commit -m "$COMMIT_MSG"
else
  echo "==> No staged changes to commit."
fi

if [ "$NO_PUSH" = true ]; then
  echo "==> Local commit phase complete (--no-push; git push skipped)."
  exit 0
fi

CURRENT_BRANCH="$(git rev-parse --abbrev-ref HEAD)"
if [ "$CURRENT_BRANCH" != "main" ]; then
  echo "Error: Expected branch 'main' for push, but currently on '$CURRENT_BRANCH'." >&2
  exit 1
fi

echo "==> Pushing to origin main..."
git push origin main
echo "==> Done."
