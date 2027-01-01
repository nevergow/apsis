#!/usr/bin/env bash
# Invoked only by the explicitly authorized workflow on main.
set -euo pipefail

fail() { echo "::error::$1" >&2; exit 1; }
[[ "$RUN_ID" =~ ^[1-9][0-9]*$ ]] || fail "Invalid candidate run ID"
[[ "$TAG" =~ ^v[0-9][A-Za-z0-9._-]*$ ]] || fail "Invalid release tag"
[[ "$WINDOWS_SHA256" =~ ^[[:xdigit:]]{64}$ && "$LINUX_SHA256" =~ ^[[:xdigit:]]{64}$ && "$MACOS_SHA256" =~ ^[[:xdigit:]]{64}$ ]] ||
  fail "Provide all three tested file hashes"
[[ "$GITHUB_REF" == refs/heads/main && "$(git rev-parse HEAD)" == "$GITHUB_SHA" ]] ||
  fail "Expected the exact main checkout"

repo="repos/$GITHUB_REPOSITORY"
check_source() {
  local run ci tag_sha main_sha
  run=$(gh api "$repo/actions/runs/$RUN_ID" \
    --jq '[.path, .event, .head_branch, .head_sha, .status, .conclusion, .run_attempt] | @tsv')
  [[ "$run" == "$(printf '.github/workflows/build-windows.yml\tworkflow_dispatch\tmain\t%s\tcompleted\tsuccess\t1' "$GITHUB_SHA")" ]] ||
    fail "Expected one successful, fresh candidate build from this main SHA"

  ci=$(gh api "$repo/actions/workflows/ci.yml/runs?branch=main&event=push&head_sha=$GITHUB_SHA&per_page=1" \
    --jq '.workflow_runs[0] | [.head_sha, .status, .conclusion] | @tsv')
  [[ "$ci" == "$(printf '%s\tcompleted\tsuccess' "$GITHUB_SHA")" ]] ||
    fail "CI missing, pending or failed for this commit"

  main_sha=$(gh api "$repo/git/ref/heads/main" --jq '.object.sha')
  tag_sha=$(gh api "$repo/git/ref/tags/$TAG" --jq '.object | [.type, .sha] | @tsv')
  if [[ "$tag_sha" == tag$'\t'* ]]; then
    tag_sha=$(gh api "$repo/git/tags/${tag_sha#*$'\t'}" --jq '.object | [.type, .sha] | @tsv')
  fi
  [[ "$main_sha" == "$GITHUB_SHA" && "$tag_sha" == commit$'\t'"$GITHUB_SHA" ]] ||
    fail "Tag, main and approved candidate must resolve to the same SHA"
}

check_source
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
linux=Apsis-linux-x86_64.tar.gz
win=Apsis-portable.zip
mac=Apsis-macos-arm64.dmg
gh run download "$RUN_ID" -n Apsis-linux-x86_64 -D "$stage/linux"
gh run download "$RUN_ID" -n Apsis-portable-windows -D "$stage/windows"
gh run download "$RUN_ID" -n Apsis-macos-arm64 -D "$stage/macos"
printf '%s  %s\n%s  %s\n%s  %s\n' "$WINDOWS_SHA256" "$win" "$MACOS_SHA256" "$mac" "$LINUX_SHA256" "$linux" | tr 'A-F' 'a-f' > "$stage/SHA256SUMS"
check_files() {
  (cd "$1" && shasum -a 256 --check "$stage/SHA256SUMS")
}
mv "$stage/linux/$linux" "$stage/$linux"
mv "$stage/windows/$win" "$stage/$win"
mv "$stage/macos/$mac" "$stage/$mac"
check_files "$stage"

notes="$stage/notes.md"
if [[ -f "docs/releases/$TAG.md" ]]; then
  cat "docs/releases/$TAG.md" > "$notes"
else
  printf '# %s\n' "$TAG" > "$notes"
fi
{
  printf '\n---\n\nCommit `%s` · [Build %s](%s/%s/actions/runs/%s)\n\n' \
    "$GITHUB_SHA" "$RUN_ID" "$GITHUB_SERVER_URL" "$GITHUB_REPOSITORY" "$RUN_ID"
  printf 'Windows x64 ZIP · %s bytes / macOS arm64 DMG · %s bytes / Linux x64 tar.gz · %s bytes\n\n' \
    "$(wc -c < "$stage/$win")" "$(wc -c < "$stage/$mac")" "$(wc -c < "$stage/$linux")"
  printf '### SHA-256\n\n```text\n'
  cat "$stage/SHA256SUMS"
  printf '```\n'
  printf '\n> **macOS 首次打开提示**：若系统提示无法验证开发者，请先核对镜像 SHA-256 和来源。\n'
} >> "$notes"

# A failed round-trip leaves a draft for inspection. Never replace existing assets.
gh release create "$TAG" --verify-tag --draft --title "$TAG" --notes-file "$notes" \
  "$stage/$win" "$stage/$mac" "$stage/$linux"
gh release download "$TAG" --dir "$stage/received"
check_files "$stage/received"
check_source
gh release edit "$TAG" --verify-tag --draft=false
