"""Executable developer tools from the registered Flutter SDK."""

visibility(["//flutter"])

_TOOLCHAIN = "//flutter/private:flutter_toolchain_type"

def _dev_tool_impl(ctx):
    toolchain = ctx.toolchains[_TOOLCHAIN].flutter
    launcher = ctx.actions.declare_file(ctx.label.name + ".sh")
    sdk_marker = "flutter_dev_tools/sdk_version.json"
    dart_key = "flutter_dev_tools/dart"
    snapshot_key = "flutter_dev_tools/flutter_tools.snapshot"
    package_config_key = "flutter_dev_tools/flutter_tools_package_config.json"
    script = """#!/usr/bin/env bash
set -euo pipefail
runfiles_dir="${{RUNFILES_DIR:-$0.runfiles}}"
sdk_marker="$runfiles_dir/_main/{sdk_marker}"
dart="$runfiles_dir/_main/{dart_key}"
snapshot="$runfiles_dir/_main/{snapshot_key}"
package_config="$runfiles_dir/_main/{package_config_key}"
if [[ ! -e "$sdk_marker" || ! -e "$dart" ]]; then
  echo "Flutter SDK runfiles are missing" >&2
  exit 1
fi
sdk_version="$(python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$sdk_marker")"
export FLUTTER_ROOT="$(dirname "$(dirname "$(dirname "$sdk_version")")")"
export FLUTTER_ALREADY_LOCKED=true
if [[ -n "${{BUILD_WORKING_DIRECTORY:-}}" ]]; then cd "$BUILD_WORKING_DIRECTORY"; fi
if [[ "{tool}" == "flutter" ]]; then
  command=""
  args=("$@")
  index=0
  while ((index < ${{#args[@]}})); do
    arg="${{args[$index]}}"
    case "$arg" in
      --)
        index=$((index + 1))
        if ((index < ${{#args[@]}})); then command="${{args[$index]}}"; fi
        break
        ;;
      --device-id|--wrap-column|--packages|--debug-logs-dir|--local-engine|--local-engine-host|--local-engine-src-path|--local-web-sdk)
        index=$((index + 2))
        continue
        ;;
      -*)
        if [[ "$arg" =~ ^-[vh]*d$ ]]; then
          index=$((index + 2))
          continue
        fi
        ;;
    esac
    if [[ "$arg" != -* ]]; then command="$arg"; break; fi
    index=$((index + 1))
  done
  case "$command" in
    upgrade|downgrade|channel|precache|update-packages|build|assemble)
      echo "flutter $command is unavailable for the Bazel-provisioned SDK; select a version with flutter.sdk(version = …) in MODULE.bazel or use bazel build." >&2
      exit 2
      ;;
    run|drive|install|widget-preview)
      echo "flutter $command can download device or web artifacts into the provisioned SDK. Use host Flutter for this command for now." >&2
      exit 2
      ;;
    test)
      echo "flutter test can download device or web artifacts into the provisioned SDK. Use bazel test for tests and host Flutter for running on a device for now." >&2
      exit 2
      ;;
  esac
  exec "$dart" --packages="$package_config" "$snapshot" --no-version-check "$@"
fi
exec "$dart" "$@"
"""
    script = script.format(
        sdk_marker = sdk_marker,
        dart_key = dart_key,
        snapshot_key = snapshot_key,
        package_config_key = package_config_key,
        tool = ctx.attr.tool,
    )
    ctx.actions.write(launcher, script, is_executable = True)
    return DefaultInfo(
        executable = launcher,
        runfiles = ctx.runfiles(symlinks = {
            sdk_marker: toolchain.sdk_version,
            dart_key: toolchain.dart,
            snapshot_key: toolchain.tools_snapshot,
            package_config_key: toolchain.tools_package_config,
        }),
    )

def _pub_get_all_impl(ctx):
    toolchain = ctx.toolchains[_TOOLCHAIN].flutter
    launcher = ctx.actions.declare_file(ctx.label.name + ".sh")
    sdk_marker = "flutter_pub_get_all/sdk_version.json"
    dart_key = "flutter_pub_get_all/dart"
    snapshot_key = "flutter_pub_get_all/flutter_tools.snapshot"
    package_config_key = "flutter_pub_get_all/flutter_tools_package_config.json"
    roots_key = "flutter_pub_get_all/roots.txt"
    script = """#!/usr/bin/env bash
set -euo pipefail
runfiles_dir="${{RUNFILES_DIR:-$0.runfiles}}"
workspace="${{BUILD_WORKSPACE_DIRECTORY:?run with bazel run}}"
sdk_marker="$runfiles_dir/_main/{sdk_marker}"
dart="$runfiles_dir/_main/{dart_key}"
snapshot="$runfiles_dir/_main/{snapshot_key}"
package_config="$runfiles_dir/_main/{package_config_key}"
roots="$runfiles_dir/_main/{roots_key}"
sdk_version="$(python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$sdk_marker")"
export FLUTTER_ROOT="$(dirname "$(dirname "$(dirname "$sdk_version")")")"
export FLUTTER_ALREADY_LOCKED=true
while IFS= read -r root; do
  (cd "$workspace/$root" && "$dart" --packages="$package_config" "$snapshot" --no-version-check pub get)
done < "$roots"
"""
    ctx.actions.write(launcher, script.format(
        sdk_marker = sdk_marker,
        dart_key = dart_key,
        snapshot_key = snapshot_key,
        package_config_key = package_config_key,
        roots_key = roots_key,
    ), is_executable = True)
    return DefaultInfo(
        executable = launcher,
        runfiles = ctx.runfiles(
            files = [ctx.file.roots],
            symlinks = {
                sdk_marker: toolchain.sdk_version,
                dart_key: toolchain.dart,
                snapshot_key: toolchain.tools_snapshot,
                package_config_key: toolchain.tools_package_config,
                roots_key: ctx.file.roots,
            },
        ),
    )

pub_get_all = rule(
    implementation = _pub_get_all_impl,
    attrs = {
        "roots": attr.label(
            allow_single_file = True,
            default = Label("@flutter_pub_roots//:roots.txt"),
        ),
    },
    executable = True,
    toolchains = [_TOOLCHAIN],
)

dev_tool = rule(
    implementation = _dev_tool_impl,
    attrs = {
        "tool": attr.string(
            mandatory = True,
            values = ["dart", "flutter"],
        ),
    },
    executable = True,
    toolchains = [_TOOLCHAIN],
)
