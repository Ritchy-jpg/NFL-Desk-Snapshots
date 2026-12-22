#!/usr/bin/env bash
# Keep a dedicated data ref. Never switch branches or change the checkout index.
set -euo pipefail
export GIT_DIR="$(git rev-parse --absolute-git-dir)"
export GIT_WORK_TREE="$PWD/.astra"
mkdir -p "$GIT_WORK_TREE"
export GIT_INDEX_FILE="$GIT_WORK_TREE/archive-index"
ref=refs/heads/astra-data
case "$1" in
 restore)
  if git ls-remote --exit-code origin "$ref" >/dev/null; then
    git fetch --filter=blob:none --no-tags --depth=1 origin "$ref"
    git rev-parse FETCH_HEAD > "$GIT_WORK_TREE/parent"
    git read-tree FETCH_HEAD
    cd "$GIT_WORK_TREE"
    git checkout-index ledger.json status.json
    (cd .. && python -m astra.integrity restore)
    if git ls-files --error-unmatch rescued.json >/dev/null 2>&1; then git checkout-index rescued.json; fi
    if git ls-files --error-unmatch rescue_failures.json >/dev/null 2>&1; then git checkout-index rescue_failures.json; fi
  else
    test "$?" -eq 2
    git read-tree --empty
  fi
  ;;
 publish)
  python -m astra.integrity publish
  cd "$GIT_WORK_TREE"
  parents=()
  if test -f parent; then parents=(-p "$(cat parent)"); fi
  git add -- index.html ledger.json status.json
  if test -f backtest.md; then git add -- backtest.md; fi
  if test -f rescued.json; then git add -- rescued.json; fi
  if test -f rescue_failures.json; then git add -- rescue_failures.json; fi
  # Only stage new files. The archive index already retains earlier snapshots.
  find history runs -type f -print0 | xargs -0 git add --
  commit=$(git -c user.name=astra-archive -c user.email=astra@users.noreply.github.com commit-tree "$(git write-tree)" "${parents[@]}" -m 'NFL observations and virtual ledger')
  git push origin "$commit:$ref"
  ;;
 *) exit 2 ;;
esac
