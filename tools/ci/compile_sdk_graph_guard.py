#!/usr/bin/env python3
"""Check SDK selection and shared dependency configurations in the fixture."""

import argparse
import json
import subprocess
import sys
from collections import defaultdict
from functools import lru_cache


def check(graph):
    targets = {x["id"]: x["label"] for x in graph["targets"]}
    fragments = {x["id"]: x for x in graph["pathFragments"]}

    @lru_cache(None)
    def path(fragment_id):
        fragment = fragments[fragment_id]
        parent = fragment.get("parentId")
        return (path(parent) + "/" if parent else "") + fragment["label"]

    artifacts = {x["id"]: path(x["pathFragmentId"]) for x in graph["artifacts"]}
    depsets = {x["id"]: x for x in graph["depSetOfFiles"]}

    @lru_cache(None)
    def inputs(dep_id):
        dep = depsets[dep_id]
        result = set(dep.get("directArtifactIds", []))
        for child in dep.get("transitiveDepSetIds", []):
            result.update(inputs(child))
        return frozenset(result)

    actions = graph["actions"]
    if not actions:
        raise ValueError("empty action graph")
    producers = {output: action for action in actions for output in action.get("outputIds", [])}
    artifact_ids = {value: key for key, value in artifacts.items()}

    def sdk_inputs(action, seen=None):
        seen = set() if seen is None else seen
        found = set()
        for dep in action.get("inputDepSetIds", []):
            for artifact in inputs(dep):
                name = artifacts[artifact]
                if name.endswith("/android.jar") and "/platforms/android-" in name:
                    found.add(name.split("/platforms/android-", 1)[1].split("/", 1)[0])
                if artifact in producers and artifact not in seen:
                    seen.add(artifact)
                    found.update(sdk_inputs(producers[artifact], seen))
        return found

    def one(label, mnemonic):
        found = [a for a in actions if targets[a["targetId"]].endswith(label) and a["mnemonic"] == mnemonic]
        if len(found) != 1:
            raise ValueError(f"expected one {label} {mnemonic}, got {len(found)}")
        return found[0]

    kotlin = "//sdk_fixture_kotlin:sdk_fixture_kotlin_compile_sdk_library"
    java = "//sdk_fixture_java:sdk_fixture_java"
    for label, mnemonic, level in [(kotlin, "KotlinCompile", "36"), (kotlin, "LinkAndroidResources", "36"), (java, "LinkAndroidResources", "37.0")]:
        action = one(label, mnemonic)
        jars = {arg.split("/platforms/android-", 1)[1].split("/", 1)[0] for arg in action.get("arguments", []) if "/platforms/android-" in arg and arg.endswith("/android.jar")}
        if jars != {level}:
            raise ValueError(f"{label} {mnemonic} SDKs {jars}, expected {level}")
    javac = one(java, "Javac")
    args = javac["arguments"]
    boot = args[args.index("--bootclasspath") + 1]
    if boot not in artifact_ids or artifact_ids[boot] not in producers:
        raise ValueError("Java bootclasspath producer missing")
    if sdk_inputs(producers[artifact_ids[boot]]) != {"37.0"}:
        raise ValueError("Java bootclasspath does not originate from SDK 37.0")
    kotlin_args = one(kotlin, "KotlinCompile")["arguments"]
    if not any("flutter_embedding" in arg for arg in kotlin_args):
        raise ValueError("Kotlin compile classpath lacks embedding")
    embedding = one("//:flutter_embedding", "Javac")
    if embedding.get("configurationId") != javac.get("configurationId"):
        raise ValueError("Flutter embedding does not use the build configuration")
    shared = defaultdict(set)
    for action in actions:
        label = targets[action["targetId"]]
        if "++maven+flutter_maven//" in label:
            shared[label].add(action.get("configurationId"))
    if not shared:
        raise ValueError("no shared Maven owners")
    duplicate = {label: configs for label, configs in shared.items() if len(configs) != 1}
    if duplicate:
        raise ValueError(f"Maven owners in multiple configurations: {duplicate}")
    print(f"SDK graph OK; {len(shared)} Maven owners each in one configuration")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bazel", default="bazel")
    parser.add_argument("--graph", help="Read a saved aquery JSON graph")
    parser.add_argument("--lockfile-mode", default="error")
    args = parser.parse_args()
    if args.graph:
        with open(args.graph, encoding="utf-8") as source:
            graph = json.load(source)
    else:
        command = [args.bazel, "aquery", "deps(//compile_sdk:app)", "--output=jsonproto", "--include_commandline", f"--lockfile_mode={args.lockfile_mode}", "--@androidsdk//:api_level=37.0", "--android_platforms=@rules_android//:arm64-v8a"]
        result = subprocess.run(command, check=True, stdout=subprocess.PIPE, text=True)
        graph = json.loads(result.stdout)
    check(graph)


if __name__ == "__main__":
    try:
        main()
    except (KeyError, ValueError, IndexError, json.JSONDecodeError, subprocess.CalledProcessError) as error:
        print(f"SDK graph check failed: {error}", file=sys.stderr)
        sys.exit(1)
