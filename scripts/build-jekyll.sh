#!/usr/bin/env bash
# Emit static HTML under docs/_site using the same GitHub Pages gem stack.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT/docs"

if ! command -v bundle >/dev/null 2>&1; then
  echo "Bundler is required. Install Ruby, then: gem install bundler" >&2
  exit 1
fi

if ! bundle check >/dev/null 2>&1; then
  bundle install
fi

# jekyll-github-metadata does not read the GitHub CLI's credentials, so pass
# its token through unless a token has already been supplied.
if [[ -z "${JEKYLL_GITHUB_TOKEN:-}" ]] && command -v gh >/dev/null 2>&1; then
  JEKYLL_GITHUB_TOKEN="$(gh auth token 2>/dev/null || true)"
  if [[ -n "$JEKYLL_GITHUB_TOKEN" ]]; then
    export JEKYLL_GITHUB_TOKEN
  else
    unset JEKYLL_GITHUB_TOKEN
  fi
fi

bundle exec jekyll build "$@"
echo "Built site -> ${ROOT}/docs/_site/"
