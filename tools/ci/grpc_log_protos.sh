#!/usr/bin/env bash
# Generates Python modules for Bazel's remote gRPC log into $1. Needs grpcio-tools.
set -euo pipefail
out=$1
src=$(mktemp -d)
fetch() {
  mkdir -p "$src/$(dirname "$3")"
  curl -fsSL -o "$src/$3" "https://raw.githubusercontent.com/$1/$2/$3"
}
bazel=9.2.0
remote_apis=78a9395b6530ba67127ad349a904b0a992c258f3
googleapis=44ad918362bdde7f074bad6f530febda91ae6150
fetch bazelbuild/bazel "$bazel" src/main/protobuf/remote_execution_log.proto
mv "$src/src/main/protobuf/remote_execution_log.proto" "$src/remote_execution_log.proto"
fetch bazelbuild/remote-apis "$remote_apis" build/bazel/remote/execution/v2/remote_execution.proto
fetch bazelbuild/remote-apis "$remote_apis" build/bazel/semver/semver.proto
for p in google/api/annotations.proto google/api/http.proto google/api/client.proto \
  google/api/launch_stage.proto google/api/field_behavior.proto google/longrunning/operations.proto \
  google/rpc/status.proto google/rpc/code.proto google/bytestream/bytestream.proto; do
  fetch googleapis/googleapis "$googleapis" "$p"
done
mkdir -p "$out"
well_known=$(python3 -c 'import grpc_tools, os; print(os.path.join(os.path.dirname(grpc_tools.__file__), "_proto"))')
(cd "$src" && python3 -m grpc_tools.protoc -I. -I"$well_known" --python_out="$out" $(find . -name '*.proto' | sed 's|^\./||'))
