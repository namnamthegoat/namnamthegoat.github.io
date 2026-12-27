#!/usr/bin/env bash
set -euo pipefail

if [ -d "/opt/homebrew/opt/ruby@3.3/bin" ]; then
  export PATH="/opt/homebrew/opt/ruby@3.3/bin:$PATH"
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

echo "==> Building Jekyll site with strict front matter..."
bundle exec jekyll build --strict_front_matter

echo "==> Running Milestone C acceptance tests..."
python3 -B -m unittest discover -s tests -p "test_*.py" -v
