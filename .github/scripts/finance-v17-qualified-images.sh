#!/usr/bin/env bash
set -euo pipefail

mode="$1"
manifest=docs/releases/0.1.51-qualified.json
repository=ildegardes/finance-v2-ha
image="ghcr.io/$repository"
version="$(jq -er .version "$manifest")"
tag="v$version"
test "$GITHUB_REPOSITORY" = "$repository"
test "${RELEASE_TAG:-$GITHUB_REF_NAME}" = "$tag"
test "$(sed -n 's/^version: "\(.*\)"/\1/p' finance-v17/config.yaml | tr -d '\r')" = "$version"
test "$(sed -n 's/^image: "\(.*\)"/\1/p' finance-v17/config.yaml | tr -d '\r')" = "$image"
grep -F "  - \"$version\"" finance-v17/config.yaml
git diff --exit-code "$(jq -er .candidate_commit "$manifest")" HEAD -- \
  finance-v17/src finance-v17/migrations finance-v17/Dockerfile finance-v17/run.sh \
  finance-v17/migrate.sh finance-v17/requirements-deploy.txt

if [[ "$mode" == publish ]]; then
  [[ "${DRAFT_RELEASE_ID:-}" =~ ^[0-9]+$ ]]
  asset_dir="$(mktemp -d)"
  release="$(gh api "/repos/$repository/releases/$DRAFT_RELEASE_ID")"
  jq -e --arg tag "$tag" --arg sha "$GITHUB_SHA" \
    '.draft and .tag_name == $tag and .target_commitish == $sha' <<< "$release" >/dev/null
  for arch in amd64 arm64; do
    file="$(jq -er ".images.$arch.file" "$manifest")"
    asset_id="$(jq -er --arg file "$file" '[.assets[] | select(.name == $file and .state == "uploaded")] | if length == 1 then .[0].id else error("asset not found") end' <<< "$release")"
    gh api -H 'Accept: application/octet-stream' "/repos/$repository/releases/assets/$asset_id" > "$asset_dir/$file"
    printf '%s  %s\n' "$(jq -er ".images.$arch.sha256" "$manifest")" "$asset_dir/$file" | sha256sum -c -
    docker load --input "$asset_dir/$file"
    source="finance-v17:$version-qualified-$arch"
    test "$(docker image inspect --format '{{.Id}}' "$source")" = "$(jq -er ".images.$arch.config" "$manifest")"
    test "$(docker image inspect --format '{{.Os}}/{{.Architecture}} {{index .Config.Labels "io.hass.version"}}' "$source")" = "linux/$arch $version"
    docker tag "$source" "$image:$version-$arch"
  done
  docker run --rm --network none --entrypoint python "$image:$version-amd64" -c '
from finance_v2 import __version__
from finance_v2.api import Application
from finance_v2.mcp_management import CONTRACT, TOOLS
from finance_v2.migrations import MIGRATIONS
import sys
assert __version__ == sys.argv[1]
assert len(MIGRATIONS) == MIGRATIONS[-1].version == 22
assert len(Application.mcp_tools(None)) + len(TOOLS) == 103
assert CONTRACT == "FINANCE-MCP-MANAGEMENT/1"
print("Version, schema 22 and 103 MCP definitions verified")
' "$version"
  printf '%s' "$GH_TOKEN" | docker login ghcr.io -u "$GITHUB_ACTOR" --password-stdin
  for arch in amd64 arm64; do
    docker push "$image:$version-$arch"
    digest="$(docker buildx imagetools inspect --format '{{.Manifest.Digest}}' "$image:$version-$arch")"
    printf '%s\n' "$digest" > "$asset_dir/$arch"
  done
  docker buildx imagetools create --tag "$image:$version" \
    "$image@$(cat "$asset_dir/amd64")" "$image@$(cat "$asset_dir/arm64")"
  docker logout ghcr.io
elif [[ "$mode" != verify ]]; then
  exit 2
fi

docker buildx imagetools inspect "$image:$version" | tee REGISTRY_IMAGES.txt
docker buildx imagetools inspect --raw "$image:$version" > REGISTRY_INDEX.json
jq -e '[.manifests[].platform | .os + "/" + .architecture] | sort == ["linux/amd64","linux/arm64"]' \
  REGISTRY_INDEX.json >/dev/null
for arch in amd64 arm64; do
  digest="$(jq -er --arg arch "$arch" '.manifests[] | select(.platform.architecture == $arch) | .digest' REGISTRY_INDEX.json)"
  test "$(docker buildx imagetools inspect --format '{{.Manifest.Digest}}' "$image:$version-$arch")" = "$digest"
  docker buildx imagetools inspect --raw "$image@$digest" > "REGISTRY_$arch.json"
  test "$(jq -er .config.digest "REGISTRY_$arch.json")" = "$(jq -er ".images.$arch.config" "$manifest")"
done
test "$(docker buildx imagetools inspect --format '{{.Manifest.Digest}}' "$image:0.1.50-open-finance.1")" = \
  "$(jq -er .previous_registry_digest "$manifest")"
printf '%s\n' "$GITHUB_SHA" > REGISTRY_SOURCE.txt
docker buildx imagetools inspect --format '{{.Manifest.Digest}}' "$image:$version" > REGISTRY_DIGEST.txt
