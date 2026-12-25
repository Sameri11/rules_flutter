#!/usr/bin/env python3
"""Check unread plugin dependencies, overrides, and mode-specific inputs."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONSUMER = ROOT / "tests/consumer"
BAZEL = os.environ.get("BAZEL", "bazel")
FLAGS = [
    "--@androidsdk//:api_level=37.0",
    "--android_platforms=@rules_android//:arm64-v8a",
]
JAVA_PLUGIN = "@sdk_fixture_plugins//sdk_fixture_java:sdk_fixture_java"
KOTLIN_PLUGIN = "@sdk_fixture_plugins//sdk_fixture_kotlin:sdk_fixture_kotlin"
JAVA_BUILD = CONSUMER / "compile_sdk/java/android/build.gradle"
KOTLIN_BUILD = CONSUMER / "compile_sdk/kotlin/android/build.gradle"
MODULE = CONSUMER / "android/config.MODULE.bazel"
LOCK = CONSUMER / "MODULE.bazel.lock"
USE_REPO = 'use_repo(plugins, "sdk_fixture_plugins", "sdk_recipe_plugins", "sdk_unmodified_plugins", "sdk_wrong_plugins")'


def _run(args):
    flags = FLAGS if args[0] in ("build", "cquery") else []
    return subprocess.run(
        [BAZEL] + args + ["--lockfile_mode=update"] + flags,
        cwd=CONSUMER,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )


def _build(target):
    result = _run(["build", "-c", "opt", target])
    if result.returncode:
        raise RuntimeError("build failed for {}:\n{}".format(target, result.stdout[-8000:]))
    return result.stdout


def _reject(target, expected):
    result = _run(["build", "-c", "opt", target])
    if result.returncode == 0:
        raise RuntimeError("{} unexpectedly built".format(target))
    for text in expected:
        if text not in result.stdout:
            raise RuntimeError("{} failed without {!r}:\n{}".format(target, text, result.stdout[-8000:]))
    return result.stdout


def _query(target, mode):
    config = "fastbuild" if mode == "debug" else "opt"
    result = _run([
        "cquery",
        target,
        "-c",
        config,
        "--output=jsonproto",
        "--@rules_flutter_core//flutter:mode={}".format(mode),
    ])
    if result.returncode:
        raise RuntimeError("{} dependency query failed:\n{}".format(mode, result.stdout[-8000:]))
    decoder = json.JSONDecoder()
    graph = None
    for start, character in enumerate(result.stdout):
        if character != "{":
            continue
        try:
            candidate, _ = decoder.raw_decode(result.stdout[start:])
        except json.JSONDecodeError:
            continue
        if isinstance(candidate, dict) and "results" in candidate:
            graph = candidate
            break
    if graph is None or not graph["results"]:
        raise RuntimeError("{} dependency query returned no results:\n{}".format(mode, result.stdout[-8000:]))
    target_rule = graph["results"][0]["target"].get("rule")
    if target_rule is None:
        raise RuntimeError("{} query result is not a rule target".format(mode))
    dependency_attributes = [attr for attr in target_rule.get("attribute", []) if attr.get("name") == "deps"]
    if len(dependency_attributes) != 1:
        raise RuntimeError("{} query result has no unique deps attribute".format(mode))
    dependencies = dependency_attributes[0].get("stringListValue", [])
    if not dependencies:
        raise RuntimeError("{} query returned an empty deps attribute".format(mode))
    return dependencies


def _selftest():
    cases = [
        ("query error", "//compile_sdk:guard_missing_target", "dependency query failed"),
        (
            "empty query",
            "deps(//compile_sdk:app) except deps(//compile_sdk:app)",
            "returned no results",
        ),
    ]
    for name, target, expected in cases:
        try:
            _query(target, "release")
        except RuntimeError as error:
            if expected not in str(error):
                raise RuntimeError("{}: expected {!r}, got {}".format(name, expected, error))
            print("PASS: {} is rejected".format(name))
        else:
            raise RuntimeError("{} unexpectedly passed".format(name))


def _project_overrides(text, entries):
    if USE_REPO not in text:
        raise RuntimeError("plugin extension insertion point not found")
    tags = "\n".join(
        'plugins.package(name = "{}", project = "sdk_fixture_plugins", artifacts = {})'.format(name, repr(artifacts))
        for name, artifacts in entries
    )
    return text.replace(USE_REPO, tags + "\n" + USE_REPO, 1)


def _mode_maven_repo(text, debug_coordinate):
    install_anchor = 'use_repo(maven, "android_ide_common_30_1_3", "flutter_maven", "plugin_maven", "rules_android_maven")'
    if install_anchor not in text:
        raise RuntimeError("Maven repository insertion point not found")
    artifacts = [
        "androidx.lifecycle:lifecycle-common:2.7.0",
        "androidx.lifecycle:lifecycle-common-java8:2.7.0",
        "androidx.lifecycle:lifecycle-process:2.7.0",
        "androidx.lifecycle:lifecycle-runtime:2.7.0",
        "androidx.fragment:fragment:1.7.1",
        "androidx.annotation:annotation:1.8.1",
        "androidx.tracing:tracing:1.2.0",
        "androidx.core:core:1.13.1",
        "androidx.window:window-java:1.2.0",
        "androidx.window:window:1.2.0",
        "androidx.exifinterface:exifinterface:1.4.1",
        "com.getkeepsafe.relinker:relinker:1.4.5",
        debug_coordinate,
    ]
    install = '''
maven.install(
    name = "flutter_maven_debug",
    artifacts = {},
    repositories = [
        "https://maven.google.com",
        "https://maven-central.storage-download.googleapis.com/maven2",
        "https://repo1.maven.org/maven2",
    ],
    version_conflict_policy = "pinned",
)
'''.format(repr(artifacts))
    return text.replace(
        install_anchor,
        install + install_anchor.replace('"rules_android_maven")', '"rules_android_maven", "flutter_maven_debug")'),
        1,
    )


def _repository_plugins_json():
    result = _run(["query", "@sdk_fixture_plugins//:plugins.json", "--output=label"])
    if result.returncode:
        raise RuntimeError("plugins.json query failed:\n{}".format(result.stdout[-8000:]))
    if "@sdk_fixture_plugins//:plugins.json" not in result.stdout:
        raise RuntimeError("plugins.json query returned no matching target:\n{}".format(result.stdout[-8000:]))
    result = _run(["info", "output_base"])
    if result.returncode:
        raise RuntimeError("output-base query failed:\n{}".format(result.stdout[-8000:]))
    base = next((Path(line.strip()) for line in result.stdout.splitlines() if Path(line.strip()).is_dir()), None)
    if base is None:
        raise RuntimeError("Bazel returned no output base:\n{}".format(result.stdout[-8000:]))
    matches = list((base / "external").glob("*sdk_fixture_plugins/plugins.json"))
    if len(matches) != 1:
        raise RuntimeError("expected one generated plugins.json, found {}".format(matches))
    return json.loads(matches[0].read_text())


def main():
    originals = {
        JAVA_BUILD: JAVA_BUILD.read_text(),
        KOTLIN_BUILD: KOTLIN_BUILD.read_text(),
        MODULE: MODULE.read_text(),
        LOCK: LOCK.read_text(),
    }
    try:
        unread_java = 'runtimeOnly(libs.x)'
        JAVA_BUILD.write_text(originals[JAVA_BUILD] + "\ndependencies {\n    " + unread_java + "\n}\n")
        message = _reject(JAVA_PLUGIN, [
            unread_java,
            "artifacts = [...]",
            "flutter build apk --config-only",
            "./gradlew -q :sdk_fixture_java:dependencies --configuration releaseRuntimeClasspath",
        ])
        if "Other plugins with unread dependency statements:" in message:
            raise RuntimeError("single-plugin diagnostic unexpectedly listed another plugin")
        _build(KOTLIN_PLUGIN)
        print("PASS: unread runtimeOnly stops only its plugin and gives the lookup/fix")

        unread_kotlin = 'runtimeOnly(libs.y)'
        KOTLIN_BUILD.write_text(originals[KOTLIN_BUILD] + "\ndependencies {\n    " + unread_kotlin + "\n}\n")
        _reject(JAVA_PLUGIN, [unread_java, "sdk_fixture_kotlin", "Other plugins with unread dependency statements:"])
        MODULE.write_text(_project_overrides(originals[MODULE], [("sdk_fixture_java", [])]))
        message = _reject(KOTLIN_PLUGIN, [unread_kotlin])
        if "Other plugins with unread dependency statements:" in message or "sdk_fixture_java" in message:
            raise RuntimeError("overridden plugin was listed among unread plugin gates:\n{}".format(message))
        MODULE.write_text(originals[MODULE])
        print("PASS: an overridden plugin is excluded from the unread-plugin list")

        with tempfile.TemporaryDirectory(prefix="plugin-dependency-literal-") as tmp:
            sentinel = Path(tmp) / "executed"
            shell_statement = 'runtimeOnly("org.example:probe:1" + "$(touch {})")'.format(sentinel)
            JAVA_BUILD.write_text(originals[JAVA_BUILD] + "\ndependencies {\n    " + shell_statement + "\n}\n")
            message = _reject(JAVA_PLUGIN, [shell_statement])
            if sentinel.exists():
                raise RuntimeError("plugin text was executed by a shell")
            print("PASS: shell syntax is printed literally and is not executed")

        JAVA_BUILD.write_text(originals[JAVA_BUILD])
        KOTLIN_BUILD.write_text(originals[KOTLIN_BUILD])
        _build(JAVA_PLUGIN)
        print("PASS: removing the declaration in the same output base unblocks the plugin")

        JAVA_BUILD.write_text(originals[JAVA_BUILD] + "\ndependencies {\n    " + unread_java + "\n}\n")
        MODULE.write_text(_project_overrides(originals[MODULE], [("sdk_fixture_java", [])]))
        _build(JAVA_PLUGIN)
        manifest = _repository_plugins_json()
        java_info = next(plugin for plugin in manifest["plugins"] if plugin["name"] == "sdk_fixture_java")
        if unread_java not in java_info["unread_dependencies"]:
            raise RuntimeError("empty artifacts override removed unread statement from plugins.json")
        print("PASS: artifacts = [] unblocks the plugin and keeps its unread statement recorded")

        coordinate = "androidx.fragment:fragment:1.7.1"
        MODULE.write_text(_project_overrides(originals[MODULE], [("sdk_fixture_java", [coordinate])]))
        labels = _query(JAVA_PLUGIN, "release")
        if "androidx_fragment_fragment" not in "\n".join(labels):
            raise RuntimeError("listed artifact was absent from the plugin dependency graph")
        print("PASS: a listed artifact unblocks the plugin and appears in its graph")

        native_gate = 'ndkBuild { path "Android.mk" }'
        JAVA_BUILD.write_text(originals[JAVA_BUILD] + "\ndependencies {\n    " + unread_java + "\n}\n" + native_gate + "\n")
        MODULE.write_text(_project_overrides(originals[MODULE], [("sdk_fixture_java", [])]))
        _reject(JAVA_PLUGIN, ["ndk_build"])
        print("PASS: artifacts override does not clear another gate reason")

        debug_coordinate = "androidx.annotation:annotation-experimental:1.4.0"
        release_coordinate = "com.google.guava:listenablefuture:1.0"
        JAVA_BUILD.write_text(
            originals[JAVA_BUILD]
            + '\ndependencies {\n    debugImplementation "' + debug_coordinate + '"\n'
            + '    releaseImplementation "' + release_coordinate + '"\n}\n'
        )
        MODULE.write_text(_mode_maven_repo(originals[MODULE], debug_coordinate))
        debug_labels = "\n".join(_query(JAVA_PLUGIN, "debug"))
        release_labels = "\n".join(_query(JAVA_PLUGIN, "release"))
        debug_name = "androidx_annotation_annotation_experimental"
        release_name = "com_google_guava_listenablefuture"
        if debug_name not in debug_labels or release_name in debug_labels:
            raise RuntimeError("debug graph has incorrect mode-specific dependencies")
        if release_name not in release_labels or debug_name in release_labels:
            raise RuntimeError("release graph has incorrect mode-specific dependencies")
        print("PASS: debug and release queries select only their own mode-specific libraries")

        project_start = 'plugins.project(\n    name = "sdk_fixture_plugins",'
        resolver = '    maven_repo = "@flutter_maven//:pin",'
        if project_start not in originals[MODULE] or resolver not in originals[MODULE]:
            raise RuntimeError("resolver test insertion point not found")
        changed_module = originals[MODULE].replace(project_start, project_start + '\n    maven_resolver = "gradle",', 1)
        MODULE.write_text(changed_module)
        _reject(JAVA_PLUGIN, ["needs separate debug and release Maven installs", 'maven_resolver = "coursier"'])
        print("PASS: a non-Coursier resolver is rejected for mode-specific libraries")
    finally:
        for path, text in originals.items():
            path.write_text(text)


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--selftest"]:
            _selftest()
        elif sys.argv[1:]:
            raise RuntimeError("usage: plugin_dependencies_probe.py [--selftest]")
        else:
            main()
    except Exception as error:
        print("FAIL: {}".format(error), file=sys.stderr)
        sys.exit(1)
