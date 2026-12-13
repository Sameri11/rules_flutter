#!/usr/bin/env python3
"""Require the APK overlay to use android_binary's zipalign and signing args."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys

MNEMONICS = ("AndroidZipAlign", "ApkSignerTool")


class GuardError(Exception):
    pass


def action_graph(returncode, stdout, stderr):
    if returncode:
        raise GuardError("aquery failed with status {}: {}".format(returncode, stderr.strip()))
    try:
        graph = json.loads(stdout)
    except json.JSONDecodeError as error:
        raise GuardError("aquery returned invalid JSON: {}".format(error)) from error
    if not graph.get("actions"):
        raise GuardError("aquery returned no actions")
    return graph


def _signature(mnemonic, arguments):
    args = list(arguments)
    if len(args) < 3:
        raise GuardError("{} action has too few arguments: {}".format(mnemonic, args))
    args[0] = "<tool>"
    if mnemonic == "AndroidZipAlign":
        if len(args) < 6:
            raise GuardError("AndroidZipAlign action has no input/output paths")
        args[-2:] = ["<path>", "<path>"]
    elif mnemonic == "ApkSignerTool":
        for index, value in enumerate(args[:-1]):
            if value in ("--ks", "--lineage", "--out"):
                args[index + 1] = "<path>"
        args[-2:] = ["<path>", "<path>"]
    return tuple(args)


def compare_graph(graph, overlay_target, binary_target):
    targets = {str(target["id"]): target["label"] for target in graph.get("targets", [])}
    actions = {}
    for action in graph.get("actions", []):
        label = targets.get(str(action.get("targetId")))
        if label in (overlay_target, binary_target) and action.get("mnemonic") in MNEMONICS:
            actions.setdefault((label, action["mnemonic"]), []).append(action)

    for mnemonic in MNEMONICS:
        overlay_actions = actions.get((overlay_target, mnemonic), [])
        binary_actions = actions.get((binary_target, mnemonic), [])
        if len(overlay_actions) != 1 or len(binary_actions) != 1:
            raise GuardError(
                "expected one {} action for each target; {} has {}, {} has {}".format(
                    mnemonic,
                    overlay_target,
                    len(overlay_actions),
                    binary_target,
                    len(binary_actions),
                ),
            )
        overlay_args = _signature(mnemonic, overlay_actions[0].get("arguments", []))
        binary_args = _signature(mnemonic, binary_actions[0].get("arguments", []))
        if overlay_args != binary_args:
            raise GuardError(
                "{} arguments differ: overlay={} binary={}".format(
                    mnemonic,
                    overlay_args,
                    binary_args,
                ),
            )


def _rejects(callback):
    try:
        callback()
    except GuardError:
        return
    raise SystemExit("FAIL: selftest accepted a rejected signing action graph")


def selftest():
    overlay = "//app:demo_app"
    binary = "//app:demo_app_binary"
    targets = [{"id": 1, "label": overlay}, {"id": 2, "label": binary}]
    actions = []
    for label_id in (1, 2):
        actions.extend([
            {
                "targetId": label_id,
                "mnemonic": "AndroidZipAlign",
                "arguments": ["tool", "-P", "16", "4", "in.apk", "aligned.apk"],
            },
            {
                "targetId": label_id,
                "mnemonic": "ApkSignerTool",
                "arguments": [
                    "tool", "sign", "--alignment-preserved", "true", "--ks", "key",
                    "--ks-pass", "pass:android", "--v1-signing-enabled", "true",
                    "--v1-signer-name", "CERT", "--v2-signing-enabled", "true",
                    "--out", "signed.apk", "aligned.apk",
                ],
            },
        ])
    graph = {"targets": targets, "actions": actions}
    compare_graph(graph, overlay, binary)

    mismatch = json.loads(json.dumps(graph))
    mismatch["actions"][1]["arguments"][3] = "false"
    _rejects(lambda: compare_graph(mismatch, overlay, binary))
    print("OK: signing guard rejects a planted argument mismatch")

    _rejects(lambda: action_graph(1, "", "query failed"))
    print("OK: signing guard rejects an aquery error")

    _rejects(lambda: action_graph(0, json.dumps({"actions": [], "targets": []}), ""))
    print("OK: signing guard rejects an empty action query")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bazel", default="bazel")
    parser.add_argument("--module", default=".")
    parser.add_argument("--target", help="public Android APK overlay label")
    parser.add_argument("--binary-target", help="underlying android_binary label")
    parser.add_argument("--bazel-arg", action="append", default=[])
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)

    if args.selftest:
        selftest()
        if not args.target and not args.binary_target:
            return 0
    if not args.target or not args.binary_target:
        parser.error("--target and --binary-target are required unless --selftest is used")

    binary = args.binary_target
    expression = 'mnemonic("AndroidZipAlign|ApkSignerTool", deps({}))'.format(args.target)
    query = subprocess.run(
        [args.bazel, "aquery", expression, "--output=jsonproto", "--include_commandline", *args.bazel_arg],
        cwd=args.module,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    try:
        graph = action_graph(query.returncode, query.stdout, query.stderr)
        compare_graph(graph, args.target, binary)
    except GuardError as error:
        print("FAIL: {}".format(error), file=sys.stderr)
        return 1
    print("OK: {} zipalign and apksigner arguments match {} (paths ignored)".format(args.target, binary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
