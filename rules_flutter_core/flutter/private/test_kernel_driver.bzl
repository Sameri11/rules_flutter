"""The test-kernel driver: a Dart program over the SDK's own front_end, built as a kernel.

- `test_kernel_driver_sources` downloads the Dart SDK archive at the revision recorded in the
  lock and derives the driver's pub closure from Flutter's lock.
- `test_kernel_driver_check` rejects a recorded revision that differs from the selected SDK,
  compiles the driver against that SDK, and forwards either the driver's sources or the empty
  fallback source set.
- `driver_dill` compiles driver.dill with the toolchain's frontend_server and VM platform.
  Paths in argv are repository-relative, and the kernel uses org-dartlang-root URIs, so the
  bytes do not depend on where the checkout is. -Dsdk_hash comes from the toolchain's Dart SDK
  revision. The driver itself rejects a -Dsdk_hash that differs from the import dill's header.
"""

load(":pub_lock_parser.bzl", "language_version", "pubspec_dependencies", "resolve_lock")

visibility(["//flutter/...", "//tests/..."])

# The compiler packages driver.dart imports, from the Dart SDK's pkg/ directory.
_SDK_PACKAGES = ["_fe_analyzer_shared", "build_integration", "front_end", "kernel", "vm"]

_OPT_OUT = "--@rules_flutter_core//flutter:test_kernel_compiler=frontend_server"
REMEDIES = "Redirect the download with --downloader_config, or use {}.".format(_OPT_OUT)

def _fetch_sdk_packages(rctx, revision, sha256):
    """Extracts pkg/ of the pinned SDK archive. Bazel's own warning names the cause of a failure."""
    url = "https://github.com/dart-lang/sdk/archive/{}.tar.gz".format(revision)
    result = rctx.download_and_extract(
        url = url,
        sha256 = sha256,
        output = "sdk/pkg",
        strip_prefix = "sdk-{}/pkg".format(revision),
        allow_fail = True,
    )
    if not result.success:
        fail("test_kernel_driver: cannot download {}; any download warning above has the cause. {}".format(url, REMEDIES))

    # Only these are compiled; pkg/ as a whole is over 300 MB.
    for package in rctx.path("sdk/pkg").readdir():
        if package.basename not in _SDK_PACKAGES:
            rctx.delete(package)
            continue
        for entry in package.readdir():
            if entry.basename not in ["lib", "pubspec.yaml"]:
                rctx.delete(entry)

_DRIVER_COMPILE_WARNING_BZL = """def _warn_driver_compile_failure_impl(ctx):
    print("WARNING: test_kernel_driver: driver compilation failed; falling back to frontend_server:\\n" + ctx.attr.message)
    return [DefaultInfo()]

warn_driver_compile_failure = rule(
    implementation = _warn_driver_compile_failure_impl,
    attrs = {"message": attr.string(mandatory = True)},
)
"""

_NO_DRIVER_BUILD = """package(default_visibility = ["//visibility:public"])

load(":driver_compile_error.bzl", "warn_driver_compile_failure")

warn_driver_compile_failure(
    name = "driver_compile_warning",
    message = {message},
)

filegroup(
    name = "srcs",
    srcs = [],
    data = [":driver_compile_warning"],
)
"""

def compile_errors(output):
    """Classifies frontend_server output for the compile-check fallback.

    Args:
      output: The compiler's combined output.

    Returns:
      The source errors, or "" when it reports anything else.
    """
    lines = output.strip().split("\n")
    result_lines = [line for line in lines if line.startswith("result ")]
    result_id = result_lines[0][len("result "):] if result_lines else ""
    lines = [line for line in lines if not result_id or result_id not in line]
    errors = []
    for line in lines:
        if "Internal problem:" in line:
            return ""
        if line.startswith("Error: "):
            errors.append(line)
        elif ": Error: " in line:
            errors.append(line)
    if not errors:
        return ""

    for line in errors:
        if line.startswith("Error: "):
            return ""
        location = line.partition(": Error: ")[0]
        position = location.rsplit(":", 2)
        if len(position) != 3 or not position[1].isdigit() or not position[2].isdigit():
            return ""

    first_error = [index for index, line in enumerate(lines) if line in errors][0]
    return "\n".join(lines[first_error:first_error + 20])

def _check_driver_compiles(rctx, revision):
    """Compiles the driver once. Returns the compile errors, or "" when it compiles; fails on anything else."""

    inputs = [
        rctx.attr.driver_source,
        rctx.attr.package_config,
        rctx.attr.lock,
        rctx.attr.sdk_revision,
        rctx.attr.dartaotruntime,
        rctx.attr.frontend_server,
        rctx.attr.vm_platform,
    ]
    for source in inputs:
        rctx.watch(source)
    runtime, frontend_server, platform = [rctx.path(path) for path in inputs[4:]]
    driver = rctx.path(rctx.attr.driver_source)
    source_root = driver.dirname
    result = rctx.execute([
        runtime,
        frontend_server,
        "--target=vm",
        "--no-print-incremental-dependencies",
        "--platform=" + platform.basename,
        "--sdk-root=" + str(platform.dirname) + "/",
        "-Dsdk_hash=" + revision[:10],
        "--filesystem-root=" + str(source_root),
        "--filesystem-scheme=org-dartlang-root",
        "--packages=org-dartlang-root:///package_config.json",
        "--output-dill=" + str(rctx.path("driver-check.dill")),
        "org-dartlang-root:///" + driver.basename,
    ], environment = {name: None for name in rctx.os.environ})
    rctx.delete("driver-check.dill")
    if result.return_code == 0:
        return ""
    errors = compile_errors(result.stdout + result.stderr) if result.return_code == 254 else ""
    if not errors:
        fail("test_kernel_driver: the compile check failed with exit code {}:\n{}\nTo compile tests without the driver, use {}.".format(result.return_code, (result.stdout + result.stderr).strip(), _OPT_OUT))
    return errors

def _fetch_closure(rctx, roots, local, remedies):
    """Fetches the runtime dependency closure of `roots` at the versions of Flutter's pubspec.lock.

    Args:
      rctx: the repository context.
      roots: package names to start from.
      local: package name to directory, for packages already in the repository.
      remedies: download-failure guidance for this repository.

    Returns:
      Package name to directory, `local` included.
    """
    hosted = {p["name"]: p for p in resolve_lock(rctx.read(rctx.attr.lock))["hosted"]}
    found = {}
    wave = roots

    # Starlark has no while loop; no wave is empty before the closure is complete, so the
    # package count bounds the number of waves.
    for _ in range(len(hosted) + len(local)):
        pending = []
        for name in wave:
            if name in local:
                found[name] = local[name]
                continue
            if name not in hosted:
                fail("test_kernel_driver: Flutter's pubspec.lock has no hosted package {}".format(name))
            package = hosted[name]
            found[name] = "pub/{}-{}".format(name, package["version"])
            archive = found[name] + ".tar.gz"
            url = "{}/api/archives/{}-{}.tar.gz".format(package["url"], name, package["version"])
            pending.append((url, archive, found[name], rctx.download(
                url = url,
                sha256 = package["sha256"],
                output = archive,
                block = False,
                allow_fail = True,
            )))
        for url, archive, output, download in pending:
            if not download.wait().success:
                fail("cannot download {}; any download warning above has the cause. {}".format(url, remedies))
            rctx.extract(archive, output)
            rctx.delete(archive)
        wave = {
            dep: None
            for name in wave
            for dep in pubspec_dependencies(rctx.read(found[name] + "/pubspec.yaml"))
            if dep not in found
        }.keys()
        if not wave:
            return found
    fail("test_kernel_driver: the dependency closure did not terminate")

def _write_package_config(rctx, packages):
    rctx.file("package_config.json", json.encode_indent({
        "configVersion": 2,
        "packages": [
            {
                "languageVersion": language_version(rctx.read(root + "/pubspec.yaml")),
                "name": name,
                "packageUri": "lib/",
                "rootUri": root + "/",
            }
            for name, root in sorted(packages.items())
        ],
    }, indent = "  ") + "\n")

_BUILD = """package(default_visibility = ["//visibility:public"])

exports_files(["{main}", "package_config.json"])

filegroup(
    name = "srcs",
    srcs = glob({srcs}, allow_empty = False) + [
        "{main}",
        "package_config.json",
    ],
)
"""

def _write_build(rctx, main, packages):
    rctx.file("BUILD.bazel", _BUILD.format(
        main = main,
        srcs = json.encode([root + suffix for root in sorted(packages.values()) for suffix in ["/lib/**", "/pubspec.yaml"]]),
    ))

# Without an SDK there is nothing to build; the toolchain reports why.
_NO_SDK_BUILD = """package(default_visibility = ["//visibility:public"])

exports_files(["{main}", "package_config.json"])

filegroup(name = "srcs")
"""

_NO_SDK_CHECK_BUILD = """package(default_visibility = ["//visibility:public"])

filegroup(name = "srcs")
"""

def _test_kernel_driver_sources_impl(rctx):
    rctx.file("driver.dart", rctx.read(rctx.attr.driver_source))
    if not rctx.attr.sdk_sha256:
        rctx.file("package_config.json", "{}\n")
        rctx.file("BUILD.bazel", _NO_SDK_BUILD.format(main = "driver.dart"))
        return rctx.repo_metadata(reproducible = True)
    _fetch_sdk_packages(rctx, rctx.attr.revision, rctx.attr.sdk_sha256)
    packages = _fetch_closure(rctx, _SDK_PACKAGES, {name: "sdk/pkg/" + name for name in _SDK_PACKAGES}, REMEDIES)
    _write_package_config(rctx, packages)
    _write_build(rctx, "driver.dart", packages)
    return rctx.repo_metadata(reproducible = True)

test_kernel_driver_sources = repository_rule(
    implementation = _test_kernel_driver_sources_impl,
    doc = "The sha256-verified SDK package sources at the recorded Dart revision and Flutter-lock pub closure for the driver.",
    attrs = {
        "driver_source": attr.label(allow_single_file = True, mandatory = True),
        "lock": attr.label(allow_single_file = True, mandatory = True),
        "revision": attr.string(doc = "The Dart SDK commit."),
        "sdk_sha256": attr.string(doc = "Empty when no Flutter SDK is available."),
    },
)

def _test_kernel_driver_check_impl(rctx):
    if not rctx.attr.sdk_sha256:
        rctx.file("BUILD.bazel", _NO_SDK_CHECK_BUILD)
        return rctx.repo_metadata(reproducible = False)

    revision = rctx.read(rctx.attr.sdk_revision).strip()
    if revision != rctx.attr.revision:
        fail("test_kernel_driver: MODULE.bazel.lock records Dart revision {}, but the Flutter SDK has {}. Remove the test_driver_archive_pin entry from the lock and update it with `bazel mod deps --lockfile_mode=update`.".format(rctx.attr.revision, revision))
    errors = _check_driver_compiles(rctx, revision)
    if errors:
        rctx.file("driver_compile_error.bzl", _DRIVER_COMPILE_WARNING_BZL)
        rctx.file("BUILD.bazel", _NO_DRIVER_BUILD.format(message = json.encode(errors)))
    else:
        rctx.file("BUILD.bazel", """package(default_visibility = ["//visibility:public"])

filegroup(name = "srcs", srcs = ["{sources}"])
""".format(sources = rctx.attr.sources))
    return rctx.repo_metadata(reproducible = False)

test_kernel_driver_check = repository_rule(
    implementation = _test_kernel_driver_check_impl,
    doc = "The host-specific compile check that selects the worker driver sources.",
    attrs = {
        "dartaotruntime": attr.label(allow_single_file = True, mandatory = True),
        "driver_source": attr.label(allow_single_file = True, mandatory = True),
        "frontend_server": attr.label(allow_single_file = True, mandatory = True),
        "lock": attr.label(allow_single_file = True, mandatory = True),
        "package_config": attr.label(allow_single_file = True, mandatory = True),
        "revision": attr.string(),
        "sdk_revision": attr.label(allow_single_file = True, mandatory = True),
        "sdk_sha256": attr.string(),
        "sources": attr.label(mandatory = True),
        "vm_platform": attr.label(allow_single_file = True, mandatory = True),
    },
)

def _frontend_compile(ctx, tc, main, srcs, revision, out, mnemonic, progress):
    """Compiles `main` with frontend_server. The package root is the repository holding `main`."""

    # --platform is relative to --sdk-root, which is the directory holding the platform file.
    # The package root and entry paths are repository-relative: no checkout path reaches argv.
    command = " ".join([
        "h=$(cut -c1-10 " + revision.path + ");",
        tc.dartaotruntime.path,
        tc.frontend_server.path,
        "--target=vm",
        "--no-print-incremental-dependencies",
        "--platform=" + tc.vm_platform_strong.basename,
        "--sdk-root=" + tc.vm_platform_strong.dirname + "/",
        "-Dsdk_hash=$h",
        "--filesystem-root=" + main.dirname,
        "--filesystem-scheme=org-dartlang-root",
        "--packages=org-dartlang-root:///package_config.json",
        "--output-dill=" + out.path,
        "org-dartlang-root:///" + main.basename,
    ])
    ctx.actions.run_shell(
        outputs = [out],
        inputs = srcs + [tc.frontend_server, tc.vm_platform_strong, revision],
        tools = [tc.dartaotruntime],
        command = "set -eu\n" + command + "\n",
        mnemonic = mnemonic,
        progress_message = progress,
    )

def _driver_dill_impl(ctx):
    if not ctx.files.srcs:
        return [DefaultInfo()]

    tc = ctx.toolchains["//flutter/private:flutter_toolchain_type"].flutter
    out = ctx.actions.declare_file(ctx.label.name + ".dill")
    _frontend_compile(
        ctx,
        tc,
        ctx.file.driver,
        ctx.files.srcs,
        ctx.file.revision or tc.dart_sdk_revision,
        out,
        "TestKernelDriver",
        "Compiling the test-kernel driver %{output}",
    )
    return [DefaultInfo(files = depset([out]))]

driver_dill = rule(
    implementation = _driver_dill_impl,
    doc = "driver.dill: the test-kernel driver compiled by the toolchain's frontend_server. Builds nothing when the source repository has no driver sources.",
    attrs = {
        "driver": attr.label(allow_single_file = [".dart"], mandatory = True),
        "srcs": attr.label_list(allow_files = True, mandatory = True),
        "revision": attr.label(
            allow_single_file = True,
            doc = "Test-only override of the SDK revision file; the toolchain's is used when unset.",
        ),
    },
    toolchains = ["//flutter/private:flutter_toolchain_type"],
)

def _metadata_parser_src_impl(rctx):
    if not resolve_lock(rctx.read(rctx.attr.lock))["hosted"]:
        rctx.file("parser.dart", rctx.read(rctx.attr.parser_source))
        rctx.file("BUILD.bazel", _NO_SDK_BUILD.format(main = "parser.dart"))
        return rctx.repo_metadata(reproducible = True)
    packages = _fetch_closure(rctx, ["test_core"], {}, "Redirect the download with --downloader_config.")
    rctx.file("parser.dart", rctx.read(rctx.attr.parser_source))
    _write_package_config(rctx, packages)
    _write_build(rctx, "parser.dart", packages)
    return rctx.repo_metadata(reproducible = True)

metadata_parser_src = repository_rule(
    implementation = _metadata_parser_src_impl,
    doc = "The metadata parser's source closure and package config: test_core's parseMetadata and its pub dependencies.",
    attrs = {
        "lock": attr.label(allow_single_file = True, mandatory = True),
        "parser_source": attr.label(allow_single_file = True, mandatory = True),
    },
)

def _metadata_parser_dill_impl(ctx):
    tc = ctx.toolchains["//flutter/private:flutter_toolchain_type"].flutter
    out = ctx.actions.declare_file(ctx.label.name + ".dill")
    _frontend_compile(
        ctx,
        tc,
        ctx.file.parser,
        ctx.files.srcs,
        tc.dart_sdk_revision,
        out,
        "TestMetadataParser",
        "Compiling the metadata parser %{output}",
    )
    return [DefaultInfo(files = depset([out]))]

metadata_parser_dill = rule(
    implementation = _metadata_parser_dill_impl,
    doc = "parser.dill: the metadata parser compiled by the toolchain's frontend_server. It is a host build tool only; its closure never reaches a test or app kernel.",
    attrs = {
        "parser": attr.label(allow_single_file = [".dart"], mandatory = True),
        "srcs": attr.label_list(allow_files = True, mandatory = True),
    },
    toolchains = ["//flutter/private:flutter_toolchain_type"],
)
