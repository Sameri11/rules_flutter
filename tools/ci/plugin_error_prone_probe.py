#!/usr/bin/env python3
"""Check generated-plugin Error Prone policy and its ownership boundaries."""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONSUMER = ROOT / "tests/consumer"
BAZEL = os.environ.get("BAZEL", "bazel")
FLAGS = [
    "--lockfile_mode=error",
    "--@androidsdk//:api_level=37.0",
    "--android_platforms=@rules_android//:arm64-v8a",
]
JAVA_PLUGIN = "@sdk_fixture_plugins//sdk_fixture_java:sdk_fixture_java"
KOTLIN_PLUGIN = "@sdk_fixture_plugins//sdk_fixture_kotlin:sdk_fixture_kotlin"


def _run(args):
    return subprocess.run(
        [BAZEL] + args,
        cwd=CONSUMER,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )


def _build(target):
    result = _run(["build", "-c", "opt"] + FLAGS + [target])
    if result.returncode:
        raise RuntimeError("build failed for {}:\n{}".format(target, result.stdout[-8000:]))


def _reject(target, expected, lockfile_mode="error"):
    flags = ["--lockfile_mode={}".format(lockfile_mode)] + FLAGS[1:]
    result = _run(["build", "-c", "opt"] + flags + [target])
    if result.returncode == 0:
        raise RuntimeError("{} unexpectedly built".format(target))
    expected = [expected] if isinstance(expected, str) else expected
    for text in expected:
        if text not in result.stdout:
            raise RuntimeError("{} failed without {}:\n{}".format(target, text, result.stdout[-8000:]))


def _actions(expression = None):
    if expression == None:
        expression = (
            'mnemonic("Javac|KotlinCompile", '
            'deps({}) + deps({}) + deps(//:plugin_error_prone_app_java) + '
            'deps(@rules_flutter_android//flutter/private:apk_check_tool))'
        ).format(JAVA_PLUGIN, KOTLIN_PLUGIN)
    result = _run(["aquery", expression, "--output=jsonproto", "--include_commandline"] + FLAGS)
    if result.returncode:
        raise RuntimeError("Error Prone action query failed:\n{}".format(result.stdout[-8000:]))
    decoder = json.JSONDecoder()
    graph = None
    for json_start, character in enumerate(result.stdout):
        if character != "{":
            continue
        try:
            candidate, _ = decoder.raw_decode(result.stdout[json_start:])
        except json.JSONDecodeError:
            continue
        if isinstance(candidate, dict) and "actions" in candidate:
            graph = candidate
            break
    if graph is None:
        if "Empty query results" in result.stdout:
            raise RuntimeError("Error Prone action query returned no actions")
        raise RuntimeError("action query returned no JSON graph:\n{}".format(result.stdout[-8000:]))
    actions = graph.get("actions", [])
    if not actions:
        raise RuntimeError("Error Prone action query returned no actions")
    targets = {item["id"]: item["label"] for item in graph.get("targets", [])}
    found = {"java_plugin": [], "mixed_plugin": [], "app": [], "ruleset": []}
    for action in actions:
        label = targets.get(action.get("targetId"), "")
        if action.get("mnemonic") != "Javac":
            continue
        if label.endswith("//sdk_fixture_java:sdk_fixture_java"):
            found["java_plugin"].append(action)
        if label.endswith("//sdk_fixture_kotlin:sdk_fixture_kotlin_compile_sdk_library"):
            found["mixed_plugin"].append(action)
        if label.endswith("//:plugin_error_prone_app_java"):
            found["app"].append(action)
        if label.endswith("//flutter/private:apk_check_tool"):
            found["ruleset"].append(action)
    for owner in found:
        if not found[owner]:
            raise RuntimeError("action query returned no {} compile action".format(owner))
    for owner in ["java_plugin", "mixed_plugin"]:
        missing = [action for action in found[owner] if "-XepDisableAllChecks" not in action.get("arguments", [])]
        if missing:
            raise RuntimeError("{} compile action is missing -XepDisableAllChecks: {}".format(owner, missing[0]))
    for owner in ["app", "ruleset"]:
        if any("-XepDisableAllChecks" in action.get("arguments", []) for action in found[owner]):
            raise RuntimeError("{} compile action unexpectedly disables Error Prone".format(owner))
    print("PASS: policy is on generated Java and mixed-plugin compile actions only")


def _selftest():
    cases = [
        ("query error", 'mnemonic("Javac|KotlinCompile", deps(//compile_sdk:guard_missing_target))', "guard_missing_target"),
        ("empty query", 'mnemonic("Javac|KotlinCompile", deps(//compile_sdk:app) except deps(//compile_sdk:app))', "returned no actions"),
    ]
    for name, expression, expected in cases:
        try:
            _actions(expression)
        except RuntimeError as error:
            if expected not in str(error):
                raise RuntimeError("{}: expected {!r}, got {}".format(name, expected, error))
            print("PASS: {} is rejected".format(name))
        else:
            raise RuntimeError("{} unexpectedly passed".format(name))


def _replace_method(source, method):
    end = source.rfind("}")
    if end == -1:
        raise RuntimeError("fixture class has no closing brace")
    return source[:end] + method + "\n" + source[end:]


def main():
    java_source = CONSUMER / "compile_sdk/java/android/src/main/java/probe/java/Probe.java"
    kotlin_source = CONSUMER / "compile_sdk/kotlin/android/src/main/kotlin/probe/kotlin/EqualsProbe.java"
    app_source = CONSUMER / "fixtures/plugin_error_prone_app/AppProbe.java"
    module_file = CONSUMER / "android/config.MODULE.bazel"
    recipe_file = CONSUMER / "compile_sdk/recipe.bzl"
    lock_file = CONSUMER / "MODULE.bazel.lock"
    original_java = java_source.read_text()
    original_kotlin = kotlin_source.read_text()
    original_app = app_source.read_text()
    original_module = module_file.read_text()
    original_recipe = recipe_file.read_text()
    original_lock = lock_file.read_text()
    try:
        _build(JAVA_PLUGIN)
        kotlin_source.write_text(_replace_method(original_kotlin, """
  @Override
  public boolean equals(Object other) {
    return this == other;
  }
"""))
        _build(KOTLIN_PLUGIN)
        _actions()
        kotlin_source.write_text(original_kotlin)

        app_source.write_text(_replace_method(original_app, """
  @Override
  public boolean equals(Object other) {
    return this == other;
  }
"""))
        _reject("//:plugin_error_prone_app_java", "[EqualsHashCode]")
        print("PASS: app-owned Java still fails Error Prone")
        app_source.write_text(original_app)

        java_source.write_text(_replace_method(original_java, '  public String typeError() { int value = "wrong"; return ""; }'))
        _reject(JAVA_PLUGIN, "incompatible types")
        print("PASS: ordinary Java type errors remain visible")
        java_source.write_text(original_java)

        strict_source = original_java.replace(
            "import android.Manifest;",
            "import android.Manifest;\nimport org.jetbrains.annotations.NotNull;",
        )
        strict_source = _replace_method(strict_source, '  @NotNull public String strictDependency() { return "ok"; }')
        java_source.write_text(strict_source)
        _reject(JAVA_PLUGIN, "indirect dependency")
        print("PASS: strict-deps violations remain visible")
        java_source.write_text(original_java)

        recipe = '''plugins.package(
    name = "sdk_fixture_java",
    bzl_file = "//compile_sdk:recipe.bzl",
    macro = "sdk_recipe",
    project = "sdk_recipe_plugins",
)
'''
        anchor = 'plugins.package(\n    name = "sdk_fixture_kotlin",\n    bzl_file = "//compile_sdk:recipe.bzl",'
        if anchor not in original_module:
            raise RuntimeError("recipe fixture anchor not found")
        module_file.write_text(original_module.replace(anchor, recipe + anchor, 1))
        resource_files = "resource_files = info.resource_files,"
        compile_sdk = 'compile_sdk = "36",'
        if resource_files not in original_recipe or compile_sdk not in original_recipe:
            raise RuntimeError("recipe fixture anchors not found")
        changed_recipe = original_recipe.replace(
            resource_files,
            'resource_files = [] if name == "sdk_fixture_java" else info.resource_files,',
            1,
        )
        recipe_file.write_text(
            changed_recipe.replace(
                compile_sdk,
                'compile_sdk = "37.0" if name == "sdk_fixture_java" else "36",',
                1,
            ),
        )
        _reject(
            "@sdk_recipe_plugins//sdk_fixture_java:sdk_fixture_java",
            ["[EqualsHashCode]", "probe/java/EqualsProbe.java"],
            lockfile_mode="update",
        )
        print("PASS: a Package Recipe without the policy restores Error Prone failures")
    finally:
        java_source.write_text(original_java)
        kotlin_source.write_text(original_kotlin)
        app_source.write_text(original_app)
        module_file.write_text(original_module)
        recipe_file.write_text(original_recipe)
        lock_file.write_text(original_lock)


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--selftest"]:
            _selftest()
        elif sys.argv[1:]:
            raise RuntimeError("usage: plugin_error_prone_probe.py [--selftest]")
        else:
            main()
    except Exception as error:
        print("FAIL: {}".format(error), file=sys.stderr)
        sys.exit(1)
