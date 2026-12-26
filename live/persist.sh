#!/usr/bin/env bash
# A separate non-forced Git ref. No branch switch, history deletion or staging of secrets.
set -euo pipefail
export GIT_DIR="$(git rev-parse --absolute-git-dir)"
export GIT_WORK_TREE="$PWD/.astra/live"
mkdir -p "$GIT_WORK_TREE"
export GIT_INDEX_FILE="$GIT_WORK_TREE/archive-index"
# The data tree must never inherit the source checkout's sparse patterns.
export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.sparseCheckout GIT_CONFIG_VALUE_0=false
ref=refs/heads/astra-live
case "$1" in
 restore)
  test ! -f "$GIT_INDEX_FILE"
  if git ls-remote --exit-code origin "$ref" >/dev/null; then
    git fetch --filter=blob:none --no-tags --depth=1 origin "$ref"
    git rev-parse FETCH_HEAD > "$GIT_WORK_TREE/parent"
    git read-tree FETCH_HEAD
    cd "$GIT_WORK_TREE"
    git checkout-index checkpoint.json
    head=$(python -c 'import json;print(json.load(open("checkpoint.json"))["head"])')
    [[ $head =~ ^[a-f0-9]{64}$ ]]
    git checkout-index "history/events/$head.gz"
    for f in rescued.json rescue_failures.json intel-cache.json early-state.json review-index.json; do
      if git ls-files --error-unmatch "$f" >/dev/null 2>&1; then git checkout-index "$f"; fi
    done
    if ! test -f review-index.json && test -n "$(git ls-files 'history/review-ledger/*' | head -1 || true)"; then
      touch review-missing
    fi
    if ! test -f early-state.json && test -n "$(git ls-files 'history/early/*' | head -1 || true)"; then
      touch early-missing
    fi
  else
    test "$?" -eq 2
    git read-tree --empty
  fi
  ;;
 publish)
  python -c "from live.store import restore;from live.inference import frozen;from pathlib import Path;assert restore(Path('.astra/live'),frozen()[1])['sequence']>0"
  cd "$GIT_WORK_TREE"
  parents=()
  if test -f parent; then parents=(-p "$(cat parent)"); fi
  git add -- checkpoint.json live-status.json
  if test -f market-index.json; then
    git add -- market-index.json
    if test -d markets; then find markets -type f -name '*.json' -print0 | xargs -0 -r git add --; fi
  fi
  for f in intel-cache.json intel-brief.json early-state.json early-brief.json; do if test -f "$f"; then git add -- "$f"; fi; done
  for f in rescued.json rescue_failures.json; do if test -f "$f"; then git add -- "$f"; fi; done
  # A timed-out optional import must not publish half a review.
  find history -type f -name '*.gz' ! -path 'history/review-*/*' -print0 | xargs -0 -r git add --
  if test -f review-ready; then
    git add -- review-index.json review-brief.json
    find history -type f -path 'history/review-*/*.gz' -print0 | xargs -0 -r git add --
  fi
  if test -f parent; then
    git diff --cached --exit-code --diff-filter=MDT "$(cat parent)" -- history
  fi
  commit=$(git -c user.name=astra-archive -c user.email=astra@users.noreply.github.com commit-tree "$(git write-tree)" "${parents[@]}" -m 'ASTRA NFL · prospective observations')
  git -c credential.helper='!gh auth git-credential' push origin "$commit:$ref"
  ;;
 *) exit 2 ;;
esac
