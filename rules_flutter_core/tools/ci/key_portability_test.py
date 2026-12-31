#!/usr/bin/env python3
"""Check the source-level contracts that keep Flutter actions portable."""

import argparse
import ast
import re
import sys
from pathlib import Path


FILES = {
    "repo": "flutter/private/repo.bzl",
    "defs": "flutter/private/rules.bzl",
    "android": "flutter/private/android.bzl",
    "android_defs": "flutter/defs.bzl",
    "android_app": "flutter/private/android_app.bzl",
    "android_platform": "flutter/private/android_platform.bzl",
    "compile_sdk": "flutter/private/compile_sdk.bzl",
    "plugins": "flutter/private/plugins.bzl",
    "ndk": "flutter/private/ndk.bzl",
    "test": "flutter/private/flutter_test.bzl",
    "device_test": "flutter/private/device_test.bzl",
    "test_driver": "flutter/private/test_kernel_driver.bzl",
    "test_driver_archive": "flutter/private/test_driver_archive_pin.bzl",
    "core": "flutter/private/core.bzl",
    "debug_core": "flutter/private/debug_core.bzl",
    "android_inputs": "flutter/private/android_inputs_rules.bzl",
    "apk_check": "flutter/private/apk_check.bzl",
    "dart_registrant": "flutter/private/dart_registrant.bzl",
    "pub_lock": "flutter/private/pub_lock.bzl",
    "pub_workspace": "flutter/private/pub_workspace.bzl",
    "native_build_env": "flutter/native_build_env.bzl",
    "native_strip": "flutter/private/native_strip.bzl",
    "android_integration_test": "flutter/private/integration_test_runner.bzl",
    "composition": "flutter/composition.bzl",
    "sdk_pins": "flutter/private/sdk_pins.bzl",
    "sdk_tree": "flutter/private/sdk_tree.bzl",
    "run": "flutter/private/run.bzl",
    "engine_artifact": "flutter/private/engine_artifact.bzl",
    "pub_lock_validator": "flutter/private/validate_pub_lock.py",
    "standalone": "flutter/private/standalone_asset_actions.bzl",
}

# Owned by rules_flutter_android: checked only when --android-root names that module.
ANDROID_FILES = frozenset(("android", "android_defs", "android_app", "android_platform", "compile_sdk", "plugins", "ndk", "android_inputs", "apk_check", "native_build_env", "native_strip", "android_integration_test", "composition"))
_CORE_PRIVATE_LABEL = re.compile(r"@@?rules_flutter_core[^/]*//flutter/private(?=[:/\"])")


class Checker:
    """Small AST/source-shape checks; every failure is reported at the end."""

    def __init__(self, root, android_root=None):
        self.root = root
        self.android_root = android_root
        self.sources = {}
        self.trees = {}
        self.failures = []

    def fail(self, contract, message):
        self.failures.append("FAIL {}: {}".format(contract, message))

    def _requested(self, name):
        if name in ANDROID_FILES:
            return self.android_root is not None
        return self.root is not None

    def load(self):
        for name, relative in FILES.items():
            if not self._requested(name):
                continue
            base = self.android_root if name in ANDROID_FILES else self.root
            path = base / relative
            try:
                source = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError) as error:
                self.fail("SOURCE", "{} cannot be read: {}".format(relative, error))
                continue
            self.sources[name] = source
            try:
                self.trees[name] = ast.parse(source, filename=relative)
            except SyntaxError as error:
                self.fail(
                    _file_contract(name),
                    "{} is not Python-AST compatible at line {}: {}".format(
                        relative,
                        error.lineno or "?",
                        error.msg,
                    ),
                )

    def run(self):
        self.load()
        self.check_a()
        self.check_b()
        self.check_c()
        self.check_d()
        self.check_e()
        self.check_f()
        self.check_u()
        self.check_g()
        self.check_h()
        self.check_i()
        self.check_j()
        self.check_k()
        self.check_l()
        self.check_m()
        self.check_n()
        self.check_o()
        self.check_p()
        self.check_q()
        self.check_r()
        self.check_s()
        self.check_t()
        self.check_v()
        self.check_pub_lock_validation()
        self.check_android_private()
        self.check_compile_sdk()
        self.check_run_actions()
        if self.root is not None:
            self.check_sdk_provisioning()
        return self.failures

    def check_sdk_provisioning(self):
        """Keep SDK provisioning Facts and assembled-tree contracts visible."""
        expected = {
            "sdk_pins": (
                'getattr(module_ctx, "facts", {})',
                'facts = {tag.version: pins}',
                "_pin_engine_artifacts",
                'tag_classes = {"sdk": _sdk_tag, "engine_artifact": _engine_artifact_tag, "cache_entry": _cache_entry_tag}',
            ),
            "sdk_tree": (
                "block = False",
                "download.wait()",
                '"bin/cache/artifacts/engine/common/flutter_patched_sdk"',
                '"bin/cache/artifacts/engine/common/flutter_patched_sdk_product"',
                '"bin/cache/flutter.version.json"',
            ),
            "engine_artifact": ("ctx.download_and_extract(", "sha256 = ctx.attr.sha256", 'name = "files"'),
            "run": ("ctx.actions.expand_template(", "ctx.runfiles("),
        }
        for name, fragments in expected.items():
            source = self.sources.get(name, "")
            for fragment in fragments:
                if fragment not in source:
                    self.fail("SDK", "{} must retain {}".format(FILES[name], fragment))

    def check_run_actions(self):
        for name, executable, required in (
            ("run", "sdk.dartaotruntime", ("ctx.file._foreground_source", "sdk.frontend_server", "sdk.vm_platform_strong", "sdk.dart_sdk_files")),
            ("android_app", "dart", ("apk", "ctx.file._fingerprint_tool")),
        ):
            tree = self.tree(name, "SDK")
            if tree is None:
                continue
            function = _function(tree, "_foreground_impl" if name == "run" else "_deployable_impl")
            action = _action_call(function, "run") if function else None
            if action is None or _keyword(action, "executable") is None or ast.unparse(_keyword(action, "executable")) != executable:
                self.fail("SDK", "{} must run the provisioned Dart executable".format(FILES[name]))
                continue
            inputs = _keyword(action, "inputs")
            for item in required:
                if not _contains_attr(inputs, item.split(".")) and not _contains_name(inputs, item):
                    self.fail("SDK", "{} must declare {} as an input".format(FILES[name], item))
            if _keyword(action, "env") is not None or _keyword(action, "use_default_shell_env") is not None:
                self.fail("SDK", "{} must not inherit the host environment".format(FILES[name]))

    def check_compile_sdk(self):
        if self.android_root is None:
            return
        tree = self.tree("compile_sdk", "SDK")
        if tree is None:
            return
        for name in ("_select_impl", "_reset_impl", "_forward_impl"):
            function = _function(tree, name)
            if function is None:
                self.fail("SDK", "compile_sdk.bzl must define {}".format(name))
                continue
            for node in ast.walk(function):
                if isinstance(node, ast.Attribute) and node.attr in ("actions", "os", "environ"):
                    self.fail("SDK", "{} must not create actions or read the host environment".format(name))

    def check_android_private(self):
        if self.android_root is None:
            return
        root = self.android_root / "flutter"
        if not root.is_dir():
            self.fail("T", "Android Flutter source root is missing: {}".format(root))
            return
        files = sorted(
            path
            for path in root.rglob("*")
            if path.is_file() and (path.suffix == ".bzl" or path.name.startswith("BUILD"))
        )
        if not files:
            self.fail("T", "Android Flutter source root has no Starlark or BUILD files: {}".format(root))
            return
        for path in files:
            try:
                source = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError) as error:
                self.fail("T", "{} cannot be read: {}".format(path.relative_to(self.android_root), error))
                continue
            for line_number, line in enumerate(source.splitlines(), 1):
                if _CORE_PRIVATE_LABEL.search(line):
                    relative = path.relative_to(self.android_root)
                    self.fail("T", "{}:{} references a core private target".format(relative, line_number))

    def tree(self, name, contract):
        if not self._requested(name):
            return None
        tree = self.trees.get(name)
        if tree is None:
            self.fail(contract, "{} could not be parsed; required source shape is unavailable".format(FILES[name]))
        return tree

    def check_a(self):
        tree = self.tree("repo", "A")
        if tree is None:
            return

        if _contains_string(tree, "FLUTTER_ROOT"):
            self.fail("A", "repo.bzl must not read a host Flutter SDK from FLUTTER_ROOT")
        if any(
            isinstance(node, ast.Call) and _call_path(node) == ["ctx", "which"]
            for node in ast.walk(tree)
        ):
            self.fail("A", "repo.bzl must not resolve a host Flutter SDK from PATH")

    def check_b(self):
        for name in ("defs", "android", "android_defs", "android_app", "android_platform", "run", "test", "test_driver", "core", "android_inputs", "apk_check"):
            tree = self.tree(name, "B")
            if tree is None:
                continue
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                if _call_path(node) not in (["ctx", "actions", "run"], ["ctx", "actions", "run_shell"]):
                    continue
                forbidden = [
                    keyword.arg
                    for keyword in node.keywords
                    if keyword.arg in ("env", "environment", "use_default_shell_env")
                ]
                if forbidden:
                    self.fail(
                        "B",
                        "{} action call must not use {}".format(
                            _call_path(node)[-1], ", ".join(sorted(forbidden))
                        ),
                    )

    def check_c(self):
        tree = self.tree("defs", "C")
        if tree is None:
            return
        function = _function(tree, "_dart_aot_kernel_impl")
        if function is None:
            self.fail("C", "{} must define _dart_aot_kernel_impl".format(FILES["defs"]))
            return

        # Execroot-relative package roots keep kernel URIs host-independent.
        added = {}
        for node in ast.walk(function):
            if not isinstance(node, ast.Call) or _call_path(node) != ["args", "add"]:
                continue
            if node.args and _string(node.args[0]) is not None:
                added[_string(node.args[0])] = node.args[1:]
        if not (added.get("--packages") and _contains_attr(added["--packages"][0], ["ctx", "file", "package_config"])):
            self.fail("C", "_dart_aot_kernel_impl must pass ctx.file.package_config to --packages")
        if not _contains_string(function, "--filesystem-root") or "--filesystem-scheme" not in added:
            self.fail("C", "_dart_aot_kernel_impl must load the package config through --filesystem-root/--filesystem-scheme")

        action = _action_call(function, "run_shell")
        if action is None:
            self.fail("C", "_dart_aot_kernel_impl must create its Dart action with ctx.actions.run_shell")
        else:
            tools = _keyword(action, "tools")
            inputs = _keyword(action, "inputs")
            for path, description in (
                (["ctx", "file", "package_config"], "the package config"),
                (["ctx", "files", "pub_srcs"], "the hub's package files (pub_srcs)"),
                (["toolchain", "sdk_packages"], "the SDK's packages (toolchain.sdk_packages)"),
            ):
                if not _contains_attr(inputs, path):
                    self.fail("C", "Dart action inputs must declare {}".format(description))
            if not _contains_attr(tools, ["toolchain", "dartaotruntime"]):
                self.fail("C", "Dart action must declare the toolchain's dartaotruntime as a tool")
            if not _contains_attr(inputs, ["toolchain", "frontend_server"]):
                self.fail("C", "Dart action inputs must declare the toolchain's frontend_server")
            if not _contains_attr(inputs, ["toolchain", "sdk_version"]):
                self.fail("C", "Dart action inputs must declare the toolchain's SDK identity")

        # Dart actions remain sandboxed and cacheable, including debug builds.
        if action is not None and _keyword(action, "execution_requirements") is not None:
            self.fail("C", "the Dart action must not set execution_requirements: it is sandboxed and cacheable")
        for token in ("no-sandbox", "local"):
            if _contains_string(tree, token):
                self.fail("C", "rules.bzl must not use the {} execution requirement".format(token))

        aot_function = _function(tree, "_dart_aot_snapshot_impl")
        if aot_function is None:
            self.fail("C", "{} must define _dart_aot_snapshot_impl".format(FILES["defs"]))
        else:
            aot_action = _action_call(aot_function, "run")
            if aot_action is None:
                self.fail("C", "_dart_aot_snapshot_impl must create its AOT action with ctx.actions.run")
            else:
                executable = _keyword(aot_action, "executable")
                if (
                    not isinstance(executable, ast.Attribute)
                    or executable.attr != "gen_snapshot_release"
                    or _call_path(executable.value) != ["_flutter_aot_toolchain"]
                ):
                    self.fail("C", "DartAotSnapshot executable must come from its declared AOT toolchain")
                aot_toolchain = _function(tree, "_flutter_aot_toolchain")
                if aot_toolchain is None or not _contains_string(aot_toolchain, "//flutter/private:flutter_aot_toolchain_type"):
                    self.fail("C", "DartAotSnapshot executable helper must read its declared AOT toolchain")
            if not _rule_uses_toolchain(tree, "dart_aot_snapshot", "//flutter/private:flutter_target_toolchain_type"):
                self.fail("C", "dart_aot_snapshot must declare the Flutter target toolchain type")
            if not _rule_uses_toolchain(tree, "dart_aot_snapshot", "//flutter/private:flutter_aot_toolchain_type"):
                self.fail("C", "dart_aot_snapshot must declare the Flutter AOT toolchain type")

        for target in (
            "_dartaotruntime",
            "_frontend_server",
            "_sdk_version",
            "_platform_product",
            "_platform_debug",
        ):
            if _rule_has_attr(tree, "dart_aot_kernel", target):
                self.fail("C", "dart_aot_kernel must not keep direct SDK attribute {}".format(target))
        if _contains_string(tree, "@flutter_sdk//:"):
            self.fail("C", "Dart rules must not contain direct @flutter_sdk label strings")
        if not _rule_uses_toolchain(tree, "dart_aot_kernel"):
            self.fail("C", "dart_aot_kernel must declare the Flutter toolchain type")
        if _rule_has_attr(tree, "dart_aot_kernel", "_mode"):
            self.fail("C", "dart_aot_kernel must not read //flutter:mode: it is AOT-only")

        jit = _function(tree, "_dart_jit_kernel_impl")
        action_fn = _function(tree, "jit_kernel_action")
        if jit is None or action_fn is None:
            self.fail("C", "{} must define _dart_jit_kernel_impl and jit_kernel_action".format(FILES["defs"]))
        else:
            if _contains_attr(jit, ["ctx", "attr", "_mode"]) or _contains_attr(action_fn, ["ctx", "attr", "_mode"]):
                self.fail("C", "jit_kernel_action must not read //flutter:mode: the debug kernel is mode-independent")
            for flag in ("--filesystem-root", "--filesystem-scheme", "--packages"):
                if not _contains_string(action_fn, flag):
                    self.fail("C", "jit_kernel_action must pass {}".format(flag))
            if not _contains_attr(jit, ["ctx", "file", "package_config"]):
                self.fail("C", "_dart_jit_kernel_impl must pass ctx.file.package_config")
            jit_action = _action_call(action_fn, "run_shell")
            if jit_action is None:
                self.fail("C", "jit_kernel_action must create its action with ctx.actions.run_shell")
            else:
                jit_inputs = _keyword(jit_action, "inputs")
                for path, description in (
                    (["pkg", "package_config"], "the package config"),
                    (["pkg", "pub_srcs"], "the hub's package files (pub_srcs)"),
                    (["toolchain", "sdk_packages"], "the SDK's packages (toolchain.sdk_packages)"),
                    (["toolchain", "frontend_server"], "the toolchain's frontend_server"),
                    (["toolchain", "sdk_version"], "the toolchain's SDK identity"),
                ):
                    if not _contains_attr(jit_inputs, path):
                        self.fail("C", "DartJitKernel inputs must declare {}".format(description))
                if not _contains_attr(_keyword(jit_action, "tools"), ["toolchain", "dartaotruntime"]):
                    self.fail("C", "DartJitKernel must declare the toolchain's dartaotruntime as a tool")
                if _keyword(jit_action, "execution_requirements") is not None:
                    self.fail("C", "DartJitKernel must not set execution_requirements: it is sandboxed and cacheable")
        for target in (
            "_dartaotruntime",
            "_frontend_server",
            "_sdk_version",
            "_platform_debug",
            "_mode",
        ):
            if _rule_has_attr(tree, "dart_jit_kernel", target):
                self.fail("C", "dart_jit_kernel must not keep direct attribute {}".format(target))
        if not _rule_uses_toolchain(tree, "dart_jit_kernel"):
            self.fail("C", "dart_jit_kernel must declare the Flutter toolchain type")

    def check_d(self):
        tree = self.tree("defs", "D")
        if tree is None:
            return
        staging = _function(tree, "_stage_flutter_assets")
        function = _function(tree, "_flutter_assets_impl")
        if staging is None or function is None:
            self.fail("D", "{} must define _stage_flutter_assets and _flutter_assets_impl".format(FILES["defs"]))
            return

        # Declare every staged file as an action input.
        stage = _named_value(staging, "files")
        for path, description in (
            (["ctx", "file", "package_config"], "the project package config"),
            (["ctx", "files", "pub_srcs"], "the hub's package files (pub_srcs)"),
            (["toolchain", "sdk_packages"], "the SDK's packages (toolchain.sdk_packages)"),
        ):
            if not _contains_attr(stage, path):
                self.fail("D", "staged files must include {}".format(description))
        if _named_value(staging, "declared_project_files") is not None:
            self.fail("D", "every staged file must be declared: no declared_project_files subset")

        action = _action_call(function, "run_shell")
        if action is None:
            self.fail("D", "_flutter_assets_impl must create its action with ctx.actions.run_shell")
        else:
            inputs = _keyword(action, "inputs")
            if not _contains_attr(inputs, ["staged", "manifest"]):
                self.fail("D", "FlutterAssets inputs must declare the generated stage manifest")
            if not _contains_attr(inputs, ["staged", "files"]):
                self.fail("D", "FlutterAssets inputs must declare every staged file (staged.files)")
            for name in ("_merger", "_stage_sdk"):
                expected = ["ctx", "file", name]
                if not _contains_attr(inputs, expected):
                    self.fail("D", "FlutterAssets inputs must declare ctx.file.{}".format(name))
            for name in ("sdk_version", "sdk_layout"):
                if not _contains_attr(inputs, ["toolchain", name]):
                    self.fail("D", "FlutterAssets inputs must declare toolchain.{}".format(name))
            if _contains_attr(inputs, ["toolchain", "flutter"]):
                self.fail("D", "FlutterAssets must use its staged SDK root, not the host launcher path")
            if not _contains_attr(inputs, ["build_env", "files"]):
                self.fail("D", "FlutterAssets inputs must declare the native build environment's files (build_env.files)")
            if _keyword(action, "tools") is not None:
                self.fail("D", "FlutterAssets must invoke the declared SDK tool tree, not a separate tools set")
            execution = _keyword(action, "execution_requirements")
            if isinstance(execution, ast.Name):
                execution = _named_value(tree, execution.id)
            if "no-remote-exec" in (_string_dict(execution) or {}):
                self.fail("D", "FlutterAssets must remain eligible for remote execution")
            for path in (
                ["toolchain", "frontend_server"],
                ["toolchain", "platform_product"],
                ["toolchain", "platform_debug"],
                ["toolchain", "dartaotruntime"],
                ["ctx", "files", "srcs"],
                ["ctx", "file", "entrypoint"],
                ["ctx", "file", "kernel"],
                ["ctx", "file", "dart_plugin_registrant"],
            ):
                if _contains_attr(function, path):
                    self.fail("D", "FlutterAssets must not reference {}: the bundle takes no kernel or entrypoint".format(".".join(path)))


        staged_calls = [
            node
            for node in ast.walk(function)
            if isinstance(node, ast.Call) and _call_path(node) == ["_stage_flutter_assets"]
        ]
        if not any(
            isinstance(_keyword(call, "use_staged_sdk"), ast.Constant) and
            _keyword(call, "use_staged_sdk").value is True
            for call in staged_calls
        ):
            self.fail("D", "FlutterAssets must derive FLUTTER_ROOT from its staged SDK tree")

        staged_command = _staged_command(tree)
        required = (
            'export PATH="/usr/bin:/bin"',
            'export FLUTTER_ALREADY_LOCKED="true"',
            'export HOME="$STAGE/home"',
            "{bundle_guard}",
        )
        if staged_command is None or any(token not in staged_command for token in required):
            self.fail("D", "staged FlutterAssets must isolate PATH, lock state, HOME, and check the bundle pubspec")

        tester = _function(tree, "_flutter_test_assets_impl")
        if tester is None:
            self.fail("D", "{} must define _flutter_test_assets_impl".format(FILES["defs"]))
        else:
            if _contains_attr(tester, ["ctx", "attr", "abis"]):
                self.fail("D", "the test assets bundle must not depend on ABIs")
            if any(isinstance(node, ast.Constant) and isinstance(node.value, str) and "ANDROID" in node.value for node in ast.walk(tester)):
                self.fail("D", "the test assets bundle must not set an Android environment")
            test_action = _action_call(tester, "run_shell")
            if test_action is None or _string_dict(_keyword(test_action, "execution_requirements")) != {"no-remote-exec": "1"}:
                self.fail("D", "FlutterTestAssets must retain no-remote-exec until its own portability gates pass")

        if _function(tree, "_kernel_blob_command") is not None:
            self.fail("D", "_kernel_blob_command must not exist: the overlay adds kernel_blob.bin, flutter_assets does not")
        if _function(tree, "_debug_kernel_command") is not None:
            self.fail("D", "_debug_kernel_command must not exist: dart_jit_kernel compiles the debug kernel")
        if _rule_decl(tree, "flutter_assets") is None:
            self.fail("D", "flutter_assets must be a plain rule(...), not a macro over a private rule")
        if _named_value(tree, "_flutter_assets") is not None:
            self.fail("D", "_flutter_assets must not exist: flutter_assets is the rule")
        for target in ("srcs", "entrypoint", "dart_plugin_registrant", "kernel", "_mode", "_flutter", "_dartaotruntime", "_frontend_server", "_platform_debug", "_sdk_version"):
            if _rule_has_attr(tree, "flutter_assets", target):
                self.fail("D", "flutter_assets must not declare {}: it takes no app sources, entrypoint or kernel".format(target))
        if _contains_string(tree, "@flutter_sdk//:"):
            self.fail("D", "Flutter asset rules must not contain direct @flutter_sdk label strings")
        if not _rule_uses_toolchain(tree, "flutter_assets"):
            self.fail("D", "flutter_assets must declare the Flutter toolchain type")
        for target, expected in (
            ("_merger", "//flutter/private:merge_native_assets.py"),
            ("_bundle_guard", "//flutter/private:check_bundle_pubspec.py"),
            ("_stage_sdk", "//flutter/private:stage_flutter_sdk.py"),
        ):
            if not _rule_attr_default(tree, "flutter_assets", target, expected):
                self.fail("D", "flutter_assets must retain {} default {}".format(target, expected))

    def check_e(self):
        tree = self.tree("android", "E")
        if tree is None:
            return


        if _contains_string(tree, "ANDROID_NDK_HOME"):
            self.fail("E", "Android action source must not use an NDK environment path")


    def check_f(self):
        tree = self.tree("plugins", "F")
        if tree is None:
            return
        template = _string(_named_value(tree, "_NATIVE_ABI_TEMPLATE"))
        if template is None:
            self.fail("F", "plugins.bzl must define _NATIVE_ABI_TEMPLATE as a string template")
        else:
            required = (
                ('build_data = ["{ndk_source_properties}"]', "NDK source.properties build_data"),
                ("CMAKE_TOOLCHAIN_FILE", "CMake toolchain cache entry"),
                ("$$EXT_BUILD_ROOT$$", "external build root"),
                ("$(execpath {ndk_source_properties})", "execpath source.properties marker"),
                ("dirname", "toolchain dirname"),
                ("realpath", "toolchain realpath"),
                ('"ANDROID_ABI"', "ABI cache entry"),
                ('"ANDROID_PLATFORM"', "API cache entry"),
                ("max-page-size=16384", "16 KB linker flag"),
            )
            for token, description in required:
                if token not in template:
                    self.fail("F", "native ABI template must retain {}".format(description))
            if re.search(r"/(?:Users|home|opt|private)/", template):
                self.fail("F", "native ABI cache entries must not contain a host absolute path")

        if _contains_name(tree, "_ndk_root") or any(
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "_ndk_root"
            for node in ast.walk(tree)
        ):
            self.fail("F", "plugins.bzl must not define or use _ndk_root")
        if _contains_string(tree, "ANDROID_NDK_HOME"):
            self.fail("F", "plugins.bzl must not capture or expand ANDROID_NDK_HOME")
        if any(isinstance(node, ast.keyword) and node.arg == "environ" for node in ast.walk(tree)):
            self.fail("F", "plugins.bzl must not declare repository environment capture")

        rule = _named_call(tree, "flutter_plugins")
        if rule is None or not _rule_attr_mandatory_string(tree, "flutter_plugins", "ndk_source_properties"):
            self.fail("F", "flutter_plugins must require the ndk_source_properties repository label")
        ext = _function(tree, "_flutter_plugins_ext_impl")
        if ext is None or not _canonical_ndk_label(ext):
            self.fail("F", "module extension must pass the canonical @androidndk_cmake ndk_source_properties label")
        if rule is None:
            self.fail("F", "plugins.bzl must define flutter_plugins with repository_rule")

    def check_u(self):
        tree = self.tree("composition", "U")
        if tree is None:
            return
        for rule_name, implementation_name, output_name in (
            ("flutter_plugin_registrant", "_registrant_impl", "GeneratedPluginRegistrant.java"),
            ("flutter_build_config", "_build_config_impl", "BuildConfig.java"),
        ):
            rule = _rule_decl(tree, rule_name)
            if rule is None or not _rule_has_attr(tree, rule_name, "_mode"):
                self.fail("U", "{} must be a mode-aware public rule".format(rule_name))
                continue
            implementation = _function(tree, implementation_name)
            if implementation is None:
                self.fail("U", "{} must define {}".format(rule_name, implementation_name))
                continue
            declaration = _action_call(implementation, "declare_file")
            declaration_path = declaration.args[0] if declaration and declaration.args else None
            if (
                not isinstance(declaration_path, ast.BinOp)
                or not isinstance(declaration_path.op, ast.Add)
                or not _contains_attr(declaration_path, ["ctx", "label", "name"])
                or not _contains_string_part(declaration_path, output_name)
            ):
                self.fail("U", "{} must declare a target-scoped Java output ending in {}".format(rule_name, output_name))
            output_name_value = next(
                (
                    _name(target)
                    for node in ast.walk(implementation)
                    if isinstance(node, ast.Assign) and node.value is declaration
                    for target in node.targets
                    if isinstance(target, ast.Name)
                ),
                None,
            )
            default_info = next(
                (
                    node
                    for node in ast.walk(implementation)
                    if isinstance(node, ast.Call) and _call_path(node) == ["DefaultInfo"]
                ),
                None,
            )
            files = _keyword(default_info, "files")
            depset = files if isinstance(files, ast.Call) and _call_path(files) == ["depset"] else None
            output_list = depset.args[0] if depset and depset.args else None
            if (
                output_name_value is None
                or not isinstance(output_list, ast.List)
                or len(output_list.elts) != 1
                or _name(output_list.elts[0]) != output_name_value
            ):
                self.fail("U", "{} must expose only its generated Java file through DefaultInfo".format(rule_name))
            if _action_call(implementation, "write") is None:
                self.fail("U", "{} must generate Java through ctx.actions.write".format(rule_name))

    def check_g(self):
        tree = self.tree("ndk", "G")
        if tree is None:
            return
        minimum = _named_value(tree, "_MIN_NDK_MAJOR")
        if not (isinstance(minimum, ast.Constant) and minimum.value == 28):
            self.fail("G", "_MIN_NDK_MAJOR must be 28")

        stub = _string(_named_value(tree, "_CMAKE_STUB_BUILD"))
        if stub is None or not all(
            token in stub
            for token in (
                "ndk_source_properties_missing",
                "ndk_source_properties",
                "ANDROID_NDK_HOME",
                "28.0.0",
                "exit 1",
            )
        ):
            self.fail("G", "no-NDK CMake stub must expose a failing diagnostic through ndk_source_properties")

        implementation = _function(tree, "_androidndk_cmake_repository_impl")
        if implementation is None:
            self.fail("G", "ndk.bzl must define _androidndk_cmake_repository_impl")
        else:
            if not _has_call_with_string(implementation, ["ctx", "path"], "source.properties"):
                self.fail("G", "real NDK repository must validate source.properties")
            if not _contains_string(implementation, "Pkg.Revision"):
                self.fail("G", "real NDK repository must read Pkg.Revision")
            if not _has_call_with_string(implementation, ["ctx", "symlink"], "source.properties"):
                self.fail("G", "real NDK repository must symlink source.properties")
            if not _has_call_with_string(implementation, ["ctx", "path"], "build/cmake/android.toolchain.cmake"):
                self.fail("G", "real NDK repository must validate the CMake toolchain")
            if not _has_name_attr(implementation, "properties", "exists"):
                self.fail("G", "real NDK repository must check source.properties existence")
            if not _has_name_attr(implementation, "toolchain_file", "exists"):
                self.fail("G", "real NDK repository must check CMake toolchain existence")
            if not _has_call_with_string(implementation, ["ctx", "os", "environ", "get"], "ANDROID_NDK_HOME"):
                self.fail("G", "only the NDK repository may read ANDROID_NDK_HOME from ctx.os.environ")

        ext_impl = _function(tree, "_android_ndk_impl")
        if ext_impl is None:
            self.fail("G", "ndk.bzl must define _android_ndk_impl")
        else:
            if _has_call_with_string(ext_impl, ["module_ctx", "getenv"], "ANDROID_NDK_HOME"):
                self.fail("G", "NDK module extension must not read ANDROID_NDK_HOME with module_ctx.getenv")
            cmake_calls = [
                node
                for node in ast.walk(ext_impl)
                if isinstance(node, ast.Call) and _call_path(node) == ["_androidndk_cmake_repository"]
            ]
            if len(cmake_calls) != 1 or not _keyword_string(cmake_calls[0], "name") == "androidndk_cmake":
                self.fail("G", "NDK module extension must always create androidndk_cmake")
            elif not any(
                isinstance(statement, ast.Expr) and statement.value is cmake_calls[0]
                for statement in ext_impl.body
            ):
                self.fail("G", "androidndk_cmake must be created unconditionally")
            cc_calls = [
                _call_path(node)[0]
                for node in ast.walk(ext_impl)
                if isinstance(node, ast.Call)
                and _call_path(node)
                and _call_path(node)[0] in ("android_ndk_repository",)
            ]
            if sorted(cc_calls) != ["android_ndk_repository"]:
                self.fail("G", "NDK module extension must always invoke upstream android_ndk_repository")

        for name, expected in (
            ("_androidndk_cmake_repository", ["ANDROID_NDK_HOME"]),
        ):
            call = _named_call(tree, name)
            values = _string_list(_keyword(call, "environ")) if call is not None else None
            if values != expected:
                self.fail("G", "{} environment declaration must be exactly ANDROID_NDK_HOME".format(name))

        if _named_call(tree, "android_ndk") is not None:
            ndk_ext = _named_call(tree, "android_ndk")
            environ = _keyword(ndk_ext, "environ")
            if environ is not None:
                self.fail("G", "android_ndk extension must not declare environ")

        env_reads = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and _call_path(node) in (
                ["ctx", "os", "environ", "get"],
            )
        ]
        if len(env_reads) != 1:
            self.fail("G", "only the NDK repository implementation may read the NDK environment")

    def check_h(self):
        regions = []
        for name in ("defs", "android", "plugins", "core", "android_inputs", "apk_check", "device_test", "composition"):
            tree = self.trees.get(name)
            if tree is None:
                continue
            regions.extend(_action_regions(name, tree))
        forbidden = (
            (re.compile(r"/(?:Users|home|opt|private)/"), "host absolute path"),
            (re.compile(r"\bPUB_CACHE\b"), "literal PUB_CACHE"),
            (re.compile(r"\$(?:\{ANDROID_NDK_HOME\}|ANDROID_NDK_HOME|\(ANDROID_NDK_HOME\))"), "direct ANDROID_NDK_HOME expansion"),
        )
        for name, region in regions:
            for pattern, description in forbidden:
                if pattern.search(region):
                    self.fail("H", "{} action/cache region contains {}".format(name, description))

    def check_i(self):
        # The test kernel worker is sandboxed and cacheable, and names every input it reads.
        # Both files it reads are core's, so the check runs only with --root.
        if not self._requested("defs"):
            return
        defs = self.tree("defs", "I")
        function = _function(defs, "_test_kernel_driver_action") if defs is not None else None
        if function is None:
            self.fail("I", "{} must define _test_kernel_driver_action".format(FILES["defs"]))
        else:
            action = _action_call(function, "run")
            if action is None:
                self.fail("I", "_test_kernel_driver_action must create its action with ctx.actions.run")
            else:
                requirements = _string_dict(_keyword(action, "execution_requirements"))
                if requirements != {"supports-workers": "1", "requires-worker-protocol": "json"}:
                    self.fail("I", "the test kernel worker must require only the worker protocol: no local, no-cache or no-sandbox")
                inputs = _keyword(action, "inputs")
                for path, description in (
                    (["pkg", "package_config"], "the package config"),
                    (["pkg", "package_name"], "the package name"),
                    (["pkg", "pub_srcs"], "the hub's package files (pub_srcs)"),
                    (["pkg", "import_dill"], "the kernel it imports (import_dill)"),
                    (["toolchain", "sdk_packages"], "the SDK's packages (toolchain.sdk_packages)"),
                    (["toolchain", "sdk_version"], "the toolchain's SDK identity"),
                ):
                    if not _contains_attr(inputs, path):
                        self.fail("I", "test kernel worker inputs must declare {}".format(description))
                if not _contains_attr(_keyword(action, "tools"), ["toolchain", "dart"]):
                    self.fail("I", "test kernel worker must declare the toolchain's dart binary as a tool")

        # Repository rules that capture host environment would key on it.
        driver = self.tree("test_driver", "I")
        if driver is not None and not _driver_environment_is_removal_only(self.sources["test_driver"]):
            self.fail("I", "test_kernel_driver.bzl may only remove environment variables for the compile check")

        archive = self.tree("test_driver_archive", "I")
        if archive is not None and any(
            (isinstance(node, ast.keyword) and node.arg == "environ")
            or (isinstance(node, ast.Attribute) and node.attr in ("environ", "getenv"))
            for node in ast.walk(archive)
        ):
            self.fail("I", "test_driver_archive_pin.bzl must not capture the host environment")

    def check_j(self):
        # A test runs with its declared env and env_inherit, and no other host state.
        tree = self.tree("test", "J")
        if tree is not None:
            runs = [
                node
                for node in ast.walk(tree)
                if isinstance(node, ast.Call) and _call_path(node) == ["RunEnvironmentInfo"]
            ]
            if len(runs) != 1:
                self.fail("J", "flutter_test.bzl must declare exactly one RunEnvironmentInfo, on the launcher test")
            else:
                if _attr_path(_keyword(runs[0], "environment")) != ["ctx", "attr", "env"]:
                    self.fail("J", "test environment must be exactly the declared env attribute")
                if _attr_path(_keyword(runs[0], "inherited_environment")) != ["ctx", "attr", "env_inherit"]:
                    self.fail("J", "inherited test environment must be exactly the declared env_inherit attribute")

        host_variable = re.compile(r"\$\{?(?:HOME|PWD|USER|TMPDIR)\b")
        host_path = re.compile(r"(?<![\w.])/(?:Users|home|opt)/|/private/(?:var|tmp)/")
        for name in ("test", "test_driver"):
            tree = self.trees.get(name)
            if tree is None:
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.keyword) and node.arg == "use_default_shell_env":
                    self.fail("J", "{} must not inherit the shell environment".format(FILES[name]))
                text = _string(node)
                if text is None:
                    continue
                if host_variable.search(text):
                    self.fail("J", "{} must not expand a host variable (HOME, PWD, USER, TMPDIR)".format(FILES[name]))
                if host_path.search(text):
                    self.fail("J", "{} must not contain a host absolute path".format(FILES[name]))

        # The test kernel's argv is part of its key, so it names no host path or variable.
        defs = self.trees.get("defs")
        if defs is not None:
            for function_name in ("_test_kernel_driver_action", "jit_kernel_action", "_dart_test_kernel_impl"):
                function = _function(defs, function_name)
                if function is None:
                    continue
                for node in ast.walk(function):
                    text = _string(node)
                    if text is not None and (host_path.search(text) or host_variable.search(text)):
                        self.fail("J", "{} must not bake a host path or variable into its action".format(function_name))

    def check_k(self):
        # Core actions declare every file they read, and stay sandboxed and cacheable.
        tree = self.tree("core", "K")
        if tree is None:
            return
        bundle = _function(tree, "assets_bundle_action")
        if bundle is None:
            self.fail("K", "{} must define assets_bundle_action".format(FILES["core"]))
        else:
            action = _action_call(bundle, "run_shell")
            if action is None:
                self.fail("K", "assets_bundle_action must create its bundle with ctx.actions.run_shell")
            else:
                if _name(_keyword(action, "inputs")) != "inputs":
                    self.fail("K", "the bundle action must take the inputs list it builds")
                declared = _assigned_values(bundle, "inputs")
                if not _any_contains_name(declared, "src"):
                    self.fail("K", "the bundle inputs must declare the asset tree (src)")
                if not _any_contains_name(declared, "kernel"):
                    self.fail("K", "the bundle inputs must declare the JIT kernel under debug (kernel)")
                for path, description in (
                    (["toolchain", "vm_isolate_snapshot"], "the engine's vm snapshot"),
                    (["toolchain", "isolate_snapshot"], "the engine's isolate snapshot"),
                ):
                    if not _any_contains_attr(declared, path):
                        self.fail("K", "the bundle inputs must declare {}".format(description))
                if _keyword(action, "execution_requirements") is not None:
                    self.fail("K", "the bundle action must not set execution_requirements: it is sandboxed and cacheable")
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and _call_path(node) in (["ctx", "actions", "run"], ["ctx", "actions", "run_shell"])
                and _keyword(node, "execution_requirements") is not None
            ):
                self.fail("K", "core.bzl actions must not set execution_requirements")
        for token in ("no-sandbox", "local", "no-cache"):
            if _contains_string(tree, token):
                self.fail("K", "core.bzl must not use the {} execution requirement".format(token))

    def check_l(self):
        # The engine strip declares the toolchain it runs, and the placeholder fails on purpose.
        tree = self.tree("android_inputs", "L")
        if tree is None:
            return
        split = _function(tree, "_split_native_impl")
        if split is None:
            self.fail("L", "{} must define _split_native_impl".format(FILES["android_inputs"]))
        else:
            strips = [
                node
                for node in ast.walk(split)
                if isinstance(node, ast.Call) and _call_path(node) == ["ctx", "actions", "run"]
            ]
            if len(strips) != 1:
                self.fail("L", "_split_native_impl must run exactly one action, the engine strip")
            else:
                strip = strips[0]
                if not _contains_attr(_keyword(strip, "executable"), ["cc_toolchain", "strip_executable"]):
                    self.fail("L", "the engine strip must run cc_toolchain.strip_executable")
                if not _contains_attr(_keyword(strip, "tools"), ["cc_toolchain", "all_files"]):
                    self.fail("L", "the engine strip must declare cc_toolchain.all_files as tools")
                if not _contains_name(_keyword(strip, "inputs"), "f"):
                    self.fail("L", "the engine strip must declare each engine library as an input")
            placeholder = _action_call(split, "run_shell")
            if placeholder is None or "exit 1" not in (_formatted_template(_keyword(placeholder, "command")) or ""):
                self.fail("L", "a split without an ABI must link a placeholder whose action fails")
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and _call_path(node) in (["ctx", "actions", "run"], ["ctx", "actions", "run_shell"])
                and _keyword(node, "execution_requirements") is not None
            ):
                self.fail("L", "android_inputs actions must not set execution_requirements: they are sandboxed and cacheable")

    def check_m(self):
        # The check's action runs its checker on the APK and every library it names.
        tree = self.tree("apk_check", "M")
        if tree is None:
            return
        function = _function(tree, "_flutter_apk_check_impl")
        if function is None:
            self.fail("M", "{} must define _flutter_apk_check_impl".format(FILES["apk_check"]))
            return
        action = _action_call(function, "run")
        if action is None:
            self.fail("M", "_flutter_apk_check_impl must create its check with ctx.actions.run")
        else:
            if not _contains_attr(_keyword(action, "executable"), ["ctx", "executable", "_checker"]):
                self.fail("M", "the check must run ctx.executable._checker")
            if not _contains_attr(_keyword(action, "tools"), ["ctx", "attr", "_checker"]):
                self.fail("M", "the check must declare the checker's files as tools")
            for name, description in (("apk", "the APK"), ("spec", "the spec"), ("inputs", "every library the spec names")):
                if not _contains_name(_keyword(action, "inputs"), name):
                    self.fail("M", "the check's inputs must declare {}".format(description))
            if _keyword(action, "execution_requirements") is not None:
                self.fail("M", "the check must not set execution_requirements: it is sandboxed and cacheable")
        if _action_call(function, "write") is None:
            self.fail("M", "the spec must be an action output written with ctx.actions.write")

    def check_n(self):
        # The registrant is a pure function of its plugins, and the hub renders it through that function.
        tree = self.tree("dart_registrant", "N")
        if tree is not None:
            render = _function(tree, "render_dart_registrant")
            if render is None:
                self.fail("N", "{} must define render_dart_registrant".format(FILES["dart_registrant"]))
            elif not _returns_registrant_format(render):
                self.fail("N", "render_dart_registrant must return _DART_REGISTRANT_TEMPLATE.format(...)")
            if _contains_name(tree, "ctx"):
                self.fail("N", "{} must not read a repository context: rendering takes only its arguments".format(FILES["dart_registrant"]))
            for name in ("_DART_REGISTRANT_TEMPLATE", "_DART_REGISTRATION"):
                text = _string(_named_value(tree, name))
                if text is None:
                    self.fail("N", "{} must define {} as a string template".format(FILES["dart_registrant"], name))
                elif _HOST_PATH.search(text) or "PUB_CACHE" in text:
                    self.fail("N", "{} must not contain a host path or PUB_CACHE".format(name))
        plugins = self.tree("plugins", "N")
        if plugins is not None:
            for name in ("_DART_REGISTRANT_TEMPLATE", "_DART_REGISTRATION"):
                if _named_value(plugins, name) is not None:
                    self.fail("N", "plugins.bzl must not keep {}: render_dart_registrant owns the template".format(name))
        pub_lock = self.tree("pub_lock", "N")
        if pub_lock is not None:
            if not _has_call_with_string(pub_lock, ["load"], ":dart_registrant.bzl"):
                self.fail("N", "pub_lock.bzl must load render_dart_registrant from :dart_registrant.bzl")
            if not _has_call(pub_lock, "render_dart_registrant"):
                self.fail("N", "pub_lock.bzl must write dart_plugin_registrant.dart with render_dart_registrant")
        rules = self.tree("defs", "N")
        if rules is not None:
            check = _function(rules, "pub_plugins_check_action")
            if check is None:
                self.fail("N", "rules.bzl must define pub_plugins_check_action")
            else:
                action = _action_call(check, "run_shell")
                if action is None:
                    self.fail("N", "pub_plugins_check_action must create its check with ctx.actions.run_shell")
                else:
                    for name in ("expected", "committed"):
                        if not _contains_name(_keyword(action, "inputs"), name):
                            self.fail("N", "the generated-file check must declare {} as an input".format(name))
                    if _keyword(action, "execution_requirements") is not None:
                        self.fail("N", "the generated-file check must not set execution_requirements")

    def check_o(self):
        # Pub registrants are selected from the hub's declared workspace metadata,
        # not by naming one root registrant target from the app.
        core = self.tree("core", "O")
        if core is not None:
            modes = {}
            for node in ast.walk(core):
                if not isinstance(node, ast.Call) or _call_path(node) != ["pub_workspace_file"]:
                    continue
                mode = _string(_keyword(node, "file"))
                workspace = _keyword(node, "workspace")
                modes.setdefault(mode, []).append(ast.unparse(workspace) if workspace is not None else None)
            if modes != {"debug": ["workspace"], "release": ["workspace"]}:
                self.fail("O", "core.bzl must select debug and release registrants through the declared PubWorkspaceInfo workspace")

        workspace_tree = self.tree("pub_workspace", "O")
        if workspace_tree is not None:
            selector = _function(workspace_tree, "_pub_workspace_file_impl")
            selected = _assigned_values(selector, "selected") if selector is not None else []
            if len(selected) != 1 or ast.unparse(selected[0]) != "workspace.members.get(ctx.label.package, workspace.root)":
                self.fail("O", "pub_workspace_file must select files from the member metadata or workspace root")
            elif not any(
                isinstance(node, ast.Call)
                and _call_path(node) == ["getattr"]
                and ast.unparse(node) == "getattr(selected, ctx.attr.file)"
                for node in ast.walk(selector)
            ):
                self.fail("O", "pub_workspace_file must return the selected member/root file")
            data = _function(workspace_tree, "_pub_workspace_impl")
            if data is None or not all(
                _contains_attr(data, path)
                for path in (
                    ["ctx", "files", "member_debug"],
                    ["ctx", "files", "member_release"],
                    ["ctx", "file", "root_debug"],
                    ["ctx", "file", "root_release"],
                )
            ):
                self.fail("O", "PubWorkspaceInfo registrants must come from declared member/root file inputs")

        pub_lock = self.tree("pub_lock", "O")
        if pub_lock is not None:
            for target in ("dart_plugin_registrant.dart", "dart_plugin_registrant_release.dart"):
                if not _contains_string_part(pub_lock, target):
                    self.fail("O", "pub_lock.bzl must generate hub file {}".format(target))

        # Hub targets a consumer names must be generated by the file that owns them.
        for target, consumer, owner in _HUB_TARGETS:
            consumer_tree = self.tree(consumer, "O")
            if consumer_tree is not None and not _contains_string_part(consumer_tree, "//:" + target):
                self.fail("O", "{} must name the hub target //:{}".format(FILES[consumer], target))
            owner_tree = self.tree(owner, "O")
            if owner_tree is not None and not _contains_string_part(owner_tree, target):
                self.fail("O", "{} must generate the hub target {}".format(FILES[owner], target))
        for name in ("pub_lock", "plugins"):
            tree = self.trees.get(name)
            if tree is None:
                continue
            for node in ast.walk(tree):
                text = _string(node)
                if text is not None and (_HOST_PATH.search(text) or "PUB_CACHE" in text):
                    self.fail("O", "{} must not write a host path or PUB_CACHE into the hub's text".format(FILES[name]))
                    break

    def check_r(self):
        # The device kernel compiles with the frontend_server compile that test
        # kernels use, from declared inputs only: the frontend runtime and
        # snapshot, the VM platform dill, the SDK packages and the SDK revision.
        # Sources are addressed as repository-relative org-dartlang-root URIs.
        # A `dart compile` action embeds the sandbox path in the dill and reads
        # SDK snapshots it never declares. It reads no host environment and no
        # home or pub-cache path either.
        tree = self.tree("device_test", "R")
        if tree is None:
            return
        function = _function(tree, "_device_kernel_impl")
        if function is None:
            self.fail("R", "{} must define _device_kernel_impl".format(FILES["device_test"]))
            return
        if _action_call(function, "run") is not None:
            self.fail("R", "the device kernel must be built by ctx.actions.run_shell, not ctx.actions.run")
        action = _action_call(function, "run_shell")
        if action is None:
            self.fail("R", "_device_kernel_impl must create its action with ctx.actions.run_shell")
            return
        declared = [_keyword(action, "inputs"), _keyword(action, "tools")]
        for path, description in (
            (["toolchain", "dartaotruntime"], "the frontend runtime (toolchain.dartaotruntime)"),
            (["toolchain", "frontend_server"], "the frontend snapshot (toolchain.frontend_server)"),
            (["toolchain", "vm_platform_strong"], "the VM platform dill (toolchain.vm_platform_strong)"),
            (["toolchain", "dart_sdk_revision"], "the SDK revision (toolchain.dart_sdk_revision)"),
            (["toolchain", "sdk_packages"], "the SDK's packages (toolchain.sdk_packages)"),
        ):
            if not any(_contains_attr(node, path) for node in declared):
                self.fail("R", "device kernel inputs or tools must declare {}".format(description))
        strings = {
            node.value
            for node in ast.walk(function)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        }
        if "compile" in strings or any("file://" in text for text in strings):
            self.fail("R", "the device kernel must not run dart compile: it embeds the sandbox path and reads undeclared SDK snapshots")
        if not any("org-dartlang-root" in text for text in strings):
            self.fail("R", "the device kernel must address its sources as org-dartlang-root URIs")
        dumped = ast.dump(function)
        if re.search(r"attr='(environ|var|getenv)'|'(HOME|PUB_CACHE)'|use_default_shell_env", dumped):
            self.fail("R", "the device kernel action reads the host environment or a home or pub-cache path")

    def check_t(self):
        tree = self.tree("android_integration_test", "T")
        if tree is None:
            return
        function = _function(tree, "_kernel_impl")
        if function is None:
            self.fail("T", "integration_test_runner.bzl must define _kernel_impl")
            return
        action = _action_call(function, "run_shell")
        if action is None:
            self.fail("T", "integration-test runner kernel must use ctx.actions.run_shell")
            return
        declared = _keyword(action, "inputs")
        if not _contains_attr(declared, ["ctx", "files", "_decoder_srcs"]):
            self.fail("T", "integration-test runner kernel inputs must include decoder sources")
        for name, description in (
            ("logic_source", "the logic source"),
            ("generated", "the main source"),
            ("frontend_server", "frontend_server"),
            ("vm_platform_strong", "vm_platform_strong"),
            ("sdk_packages", "sdk_packages"),
        ):
            if not _contains_name(declared, name) and not _contains_attr(declared, ["toolchain", name]):
                self.fail("T", "integration-test runner kernel inputs must include {}".format(description))
        if _keyword(action, "execution_requirements") is not None:
            self.fail("T", "integration-test runner kernel must not set execution_requirements")
        if _HOST_PATH.search(ast.dump(function)):
            self.fail("T", "integration-test runner kernel must not contain a host absolute path")

    def check_pub_lock_validation(self):
        if self.root is None:
            return
        tree = self.tree("defs", "PUB LOCK")
        if tree is None:
            return
        function = _function(tree, "pub_oracle_check_action")
        if function is None:
            self.fail("PUB LOCK", "rules.bzl must declare the Pub validation action")
            return
        action = _action_call(function, "run_shell")
        if action is None:
            self.fail("PUB LOCK", "Pub validation must be an action")
            return
        declared = _keyword(action, "inputs")
        if declared is None or _has_absolute_string(declared):
            self.fail("PUB LOCK", "Pub validation inputs must not contain absolute paths")
        argv_calls = [
            node
            for node in ast.walk(function)
            if isinstance(node, ast.Call) and _call_path(node) == ["args", "add"]
        ]
        if not argv_calls or any(_has_absolute_string(node) for node in argv_calls):
            self.fail("PUB LOCK", "Pub validation argv must not contain absolute paths")
        hub_tree = self.tree("pub_lock", "PUB LOCK")
        hub_impl = _function(hub_tree, "_pub_hub_impl") if hub_tree is not None else None
        lib_srcs = _assigned_values(hub_impl, "lib_srcs") if hub_impl is not None else []
        if not lib_srcs or any(
            _contains_name(value, "git_cache_srcs") or _contains_string_part(value, ".pub_git_cache")
            for value in lib_srcs
        ):
            self.fail("PUB LOCK", "the hub's :lib sources must not include the Git validation cache")

        validator_tree = self.trees.get("pub_lock_validator")
        if validator_tree is None:
            return
        home_values = _assigned_values(validator_tree, "home")
        cache_values = _assigned_values(validator_tree, "cache")
        if not any(_scratch_directory(value, "home") for value in home_values):
            self.fail("PUB LOCK", "validator HOME must use a scratch directory")
        if not any(_scratch_directory(value, "pub-cache") for value in cache_values):
            self.fail("PUB LOCK", "validator PUB_CACHE must use a scratch directory")
        env_values = _assigned_values(validator_tree, "env")
        if not any(
            _environment_uses_scratch(value, "HOME", "home")
            and _environment_uses_scratch(value, "PUB_CACHE", "cache")
            for value in env_values
        ):
            self.fail("PUB LOCK", "validator must set scratch HOME and PUB_CACHE")
        commands = _assigned_values(validator_tree, "cmd")
        if not any(_contains_string(command, "--offline") for command in commands):
            self.fail("PUB LOCK", "validator must pass --offline to Pub")

    def check_p(self):
        # The Android SDK as a native build environment: exports and the action input.
        tree = self.tree("native_build_env", "P")
        if tree is None:
            return
        if not _rule_attr_default(tree, "native_build_env", "_android_sdk", "//flutter/private:_android_sdk_marker"):
            self.fail("P", "native_build_env must default _android_sdk to //flutter/private:_android_sdk_marker")
        function = _function(tree, "_native_build_env_impl")
        if function is None:
            self.fail("P", "{} must define _native_build_env_impl".format(FILES["native_build_env"]))
            return
        source = self.sources["native_build_env"]
        for token, description in (
            ("export ANDROID_HOME=", "the ANDROID_HOME export"),
            ('export ANDROID_SDK_ROOT="$ANDROID_HOME"', "ANDROID_SDK_ROOT set from ANDROID_HOME"),
            ("$EXECROOT/{android_sdk}", "the SDK path under $EXECROOT"),
        ):
            if token not in source:
                self.fail("P", "native_build_env exports must contain {}".format(description))
        infos = [node for node in ast.walk(function) if isinstance(node, ast.Call) and _call_path(node) == ["FlutterNativeBuildEnvInfo"]]
        if not any(_keyword(call, "files") is not None and _contains_name(_keyword(call, "files"), "sdk") for call in infos):
            self.fail("P", "FlutterNativeBuildEnvInfo must carry the SDK file in files, so the action declares it as an input")

    def check_q(self):
        tree = self.tree("native_strip", "Q")
        if tree is None:
            return
        function = _function(tree, "_native_files_impl")
        if function is None or not _has_call(function, "find_cpp_toolchain", ["ctx"]):
            self.fail("Q", "raw native stripping must resolve the declared C++ toolchain")
            return
        rule = _named_call(tree, "_android_native_files")
        if rule is None or not _keyword_is_name(rule, "cfg", "_platform"):
            self.fail("Q", "raw native stripping must keep its ABI platform transition")
        if rule is None or not _keyword_is_call(rule, "toolchains", "use_cc_toolchain"):
            self.fail("Q", "raw native stripping must resolve the C++ toolchain")
        action = _action_call(function, "run")
        if action is None:
            self.fail("Q", "raw native stripping must declare an action")
            return
        if _attr_path(_keyword(action, "executable")) != ["toolchain", "strip_executable"]:
            self.fail("Q", "raw native stripping must use the declared strip executable")
        if _attr_path(_keyword(action, "tools")) != ["toolchain", "all_files"]:
            self.fail("Q", "raw native stripping must declare all C++ toolchain files")
        if not _contains_name(_keyword(action, "inputs"), "src"):
            self.fail("Q", "raw native stripping must declare each source library as an input")
        if _contains_string(tree, "ANDROID_NDK_HOME"):
            self.fail("Q", "raw native stripping must not read an NDK environment path")
        if any(
            isinstance(node, ast.Call)
            and _call_path(node) in (["ctx", "actions", "run"], ["ctx", "actions", "run_shell"])
            and any(keyword.arg in ("env", "environment", "use_default_shell_env")
                    for keyword in node.keywords)
            for node in ast.walk(tree)
        ):
            self.fail("Q", "raw native stripping must not use ambient action environment")

    def check_s(self):
        # flutter_debug_core declares no action of its own: its kernel is the shared
        # jit_kernel_action and its bundle the shared assets_bundle_action, so contracts C
        # and K cover what it runs. It reads the app only through FlutterCoreInfo, reads
        # no build mode, and names no host state.
        tree = self.tree("debug_core", "S")
        if tree is None:
            return
        for node in ast.walk(tree):
            path = _call_path(node) if isinstance(node, ast.Call) else None
            if path and path[:2] == ["ctx", "actions"] and path[-1] in ("run", "run_shell", "write", "expand_template", "symlink"):
                self.fail("S", "debug_core.bzl must not declare actions of its own; use the shared kernel and bundle")
            if path and (path[-1] == "same_package_label" or path == ["native", "package_relative_label"]):
                self.fail("S", "debug_core.bzl must not derive the app's labels; the app's FlutterCoreInfo carries what it needs")
        for name in ("jit_kernel_action", "assets_bundle_action"):
            if not _has_call(tree, name):
                self.fail("S", "debug_core.bzl must build through the shared {} action".format(name))
        if _contains_attr(tree, ["ctx", "attr", "_mode"]):
            self.fail("S", "debug_core.bzl must not read //flutter:mode: the debug artifact is debug by construction")
        for node in ast.walk(tree):
            text = _string(node)
            if text is not None and text.startswith("//flutter:mode"):
                self.fail("S", "debug_core.bzl must not name //flutter:mode")

        # Each pkg field comes from the app's provider or the rule's own srcs, so a
        # dropped or substituted input changes the shape and fails here.
        expected = {
            "package_name": "app[FlutterPubspecInfo].package_name",
            "package_config": "core.package_config",
            "pub_srcs": "core.pub_srcs",
            "path_deps": "core.path_deps",
            "srcs": "core.srcs + ctx.files.srcs",
            "registrant": "core.debug_registrant",
            "registrant_path": "core.registrant_path",
            "lib": "core.lib",
            "import_dill": "None",
        }
        structs = [node for node in ast.walk(tree) if isinstance(node, ast.Call) and _call_path(node) == ["struct"]]
        if len(structs) != 1:
            self.fail("S", "the debug kernel must build exactly one pkg struct")
        else:
            values = {keyword.arg: ast.unparse(keyword.value) for keyword in structs[0].keywords}
            if values != expected:
                self.fail("S", "the debug kernel's pkg struct must take each field from the app's FlutterCoreInfo or ctx.files.srcs: {}".format(values))
        kernel = _function(tree, "_flutter_debug_kernel_impl")
        if kernel is None or "app[FlutterCoreInfo]" not in ast.unparse(kernel):
            self.fail("S", "_flutter_debug_kernel_impl must read the transitioned app through FlutterCoreInfo")
        bundle = _function(tree, "_flutter_debug_bundle_impl")
        if bundle is None or "core.mode_free_assets" not in ast.unparse(bundle):
            self.fail("S", "_flutter_debug_bundle_impl must overlay the app's selected mode-free assets from FlutterCoreInfo")

        # The provider's files and registrant are declared app inputs; its workspace
        # path records which PubWorkspaceInfo member (or root) supplied them.
        core = self.tree("core", "S")
        if core is None:
            return
        info = [node for node in ast.walk(core) if isinstance(node, ast.Call) and _call_path(node) == ["FlutterCoreInfo"]]
        if len(info) != 1:
            self.fail("S", "core.bzl must construct exactly one FlutterCoreInfo")
        else:
            fields = {keyword.arg: ast.unparse(keyword.value) for keyword in info[0].keywords}
            filled = {
                "package_config": "ctx.file.package_config",
                "pub_srcs": "ctx.files.pub_srcs",
                "srcs": "ctx.files.srcs",
                "path_deps": "ctx.files.path_deps",
                "debug_registrant": "ctx.file.debug_registrant",
                "registrant_path": "library_path(ctx, ctx.file.debug_registrant, 'dart_plugin_registrant') if ctx.file.debug_registrant else ''",
                "lib": "lib_root(ctx.label)",
                "mode_free_assets": "mode_free_assets[0]",
                "workspace_path": "workspace_path",
            }
            link_outputs = fields.pop("native_link_outputs", "")
            if "ctx.attr.mode_free_assets" not in link_outputs or "native_link_outputs" not in link_outputs:
                self.fail("S", "FlutterCoreInfo must carry native link outputs from the selected mode-free assets")
            if fields != filled:
                self.fail("S", "FlutterCoreInfo must carry declared app files and the selected PubWorkspaceInfo member path: {}".format(fields))
        host_variable = re.compile(r"\$\{?(?:HOME|PWD|USER|TMPDIR)\b")
        for node in ast.walk(tree):
            text = _string(node)
            if text is not None and (_HOST_PATH.search(text) or host_variable.search(text) or "PUB_CACHE" in text):
                self.fail("S", "debug_core.bzl must not name a host path, variable or the pub cache")


    def check_v(self):
        tree = self.tree("standalone", "V")
        if tree is None:
            return
        kernel = _function(tree, "_standalone_payload_kernel_impl")
        action = _action_call(kernel, "run") if kernel else None
        if action is None or ast.unparse(_keyword(action, "executable")) != "sdk.dartaotruntime":
            self.fail("V", "the standalone generator kernel must compile with the provisioned dartaotruntime")
        else:
            inputs = _keyword(action, "inputs")
            for item in ("ctx.file._payload", "config", "generator", "sdk.frontend_server", "sdk.vm_platform_strong"):
                if not (_contains_attr(inputs, item.split(".")) or _contains_name(inputs, item)):
                    self.fail("V", "the standalone generator kernel must declare {} as an input".format(item))
            if not _blocks_network(action):
                self.fail("V", "the standalone generator kernel must compile without network access")
        bundle = _function(tree, "_standalone_asset_bundle_impl")
        if bundle is None:
            self.fail("V", "standalone_asset_actions.bzl must define _standalone_asset_bundle_impl")
            return
        if not _rule_has_attr(tree, "standalone_asset_bundle_rule", "test_bundle"):
            self.fail("V", "standalone_asset_bundle_rule must expose test_bundle")
        if not _contains_attr(bundle, ["ctx", "attr", "test_bundle"]):
            self.fail("V", "tester bundle behavior must use the declared test_bundle attribute")
        if not any(
            isinstance(node, ast.If)
            and _contains_attr(node.test, ["ctx", "attr", "test_bundle"])
            and any(
                isinstance(call, ast.Call)
                and _call_path(call) == ["args", "add"]
                and len(call.args) >= 2
                and _string(call.args[0]) == "--test-bundle"
                and _string(call.args[1]) == "true"
                for statement in node.body
                for call in ast.walk(statement)
            )
            for node in ast.walk(bundle)
        ):
            self.fail("V", "FlutterStandalonePayload must add --test-bundle true only for tester bundles")
        core = self.tree("core", "V")
        core_calls = [
            node for node in ast.walk(core)
            if isinstance(node, ast.Call) and _call_path(node) == ["standalone_asset_bundle_rule"]
        ] if core is not None else []
        tester_calls = [
            node for node in core_calls
            if isinstance(_keyword(node, "test_bundle"), ast.Constant)
            and _keyword(node, "test_bundle").value is True
        ]
        if len(tester_calls) != 1:
            self.fail("V", "flutter_core must route host-test assets through one tester-mode standalone action")
        elif _string_list(_keyword(tester_calls[0], "shader_args")) != ["--sksl", "--runtime-stage-vulkan"]:
            self.fail("V", "tester shader flags must remain the Flutter tester backend constants in core")
        actions = [
            node
            for node in ast.walk(bundle)
            if isinstance(node, ast.Call) and _call_path(node) in (["ctx", "actions", "run"], ["ctx", "actions", "run_shell"])
        ]
        mnemonics = sorted(_keyword_string(node, "mnemonic") or "" for node in actions)
        if mnemonics != ["FlutterStandalonePayload", "FlutterStandaloneShader"]:
            self.fail("V", "the standalone bundle must run only shader and payload actions, got {}".format(mnemonics))
        shader = _action_call(bundle, "run_shell")
        if shader is not None:
            if not _contains_name(_keyword(shader, "tools"), "impellerc"):
                self.fail("V", "standalone shaders must compile with the declared impellerc tool")
            for item in ("shader", "shader_includes"):
                if not _contains_name(_keyword(shader, "inputs"), item):
                    self.fail("V", "standalone shaders must declare {} as an input".format(item))
            if not _contains_attr(_keyword(shader, "arguments"), ["ctx", "attr", "shader_args"]):
                self.fail("V", "standalone shader backend flags must come from the platform's shader_args")
            if not _blocks_network(shader):
                self.fail("V", "standalone shaders must compile without network access")
        payload = _action_call(bundle, "run")
        if payload is not None:
            if not _contains_name(_keyword(payload, "tools"), "impellerc"):
                self.fail("V", "the standalone payload must declare impellerc as a tool")
            if not any(
                isinstance(call, ast.Call)
                and _call_path(call) == ["args", "add"]
                and len(call.args) >= 2
                and _string(call.args[0]) == "--shader-args"
                and _contains_attr(call.args[1], ["ctx", "attr", "shader_args"])
                for call in ast.walk(bundle)
            ):
                self.fail("V", "the standalone payload must pass the platform's shader_args")
            if ast.unparse(_keyword(payload, "executable")) != "ctx.executable._dartvm":
                self.fail("V", "the standalone payload must run the provisioned Dart VM")
            if "dart_sdk_files" in ast.unparse(bundle) or "toolchain.dart" in ast.unparse(bundle):
                self.fail("V", "the standalone payload must not declare the Dart SDK tree or the dart launcher")
            inputs = None
            for node in ast.walk(bundle):
                if isinstance(node, ast.Assign) and [_name(target) for target in node.targets] == ["inputs"]:
                    inputs = node.value
            if _name(_keyword(payload, "inputs")) != "inputs" or inputs is None:
                self.fail("V", "the standalone payload must declare its inputs depset")
            elif ".add_all(inputs)" not in ast.unparse(bundle):
                self.fail("V", "the standalone payload must pass its declared inputs to the generator")
            else:
                for item in (
                    "payload_kernel", "pubspec", "package_config_input", "graph", "font", "shaders", "shader_includes",
                    "ctx.files._sdk_packages", "ctx.files.assets",
                    "ctx.files.pub_srcs", "ctx.files.path_deps", "hook_outputs.manifest",
                ):
                    if not (_contains_attr(inputs, item.split(".")) or _contains_name(inputs, item)):
                        self.fail("V", "the standalone payload must declare {} as an input".format(item))
            if not _blocks_network(payload):
                self.fail("V", "the standalone payload must run without network access")
        producer = _function(tree, "_native_hooks_kernel_impl")
        producer_action = _action_call(producer, "run") if producer else None
        if producer_action is None or _keyword_string(producer_action, "mnemonic") != "FlutterNativeHooksKernel":
            self.fail("V", "the native hooks kernel producer must exist")
        else:
            producer_inputs = ast.unparse(_keyword(producer_action, "inputs"))
            producer_arguments = ast.unparse(_keyword(producer_action, "arguments"))
            producer_tools = ast.unparse(_keyword(producer_action, "tools"))
            if "ctx.file._runner" not in producer_inputs or "ctx.file._capability" not in producer_inputs:
                self.fail("V", "the native hooks kernel must declare its runner and capability inputs")
            for item in ("sdk.tools_package_config", "sdk.tools_packages", "sdk.sdk_packages", "sdk.frontend_server", "sdk.vm_platform_strong"):
                if item not in producer_inputs:
                    self.fail("V", "the native hooks kernel must declare {}".format(item))
            if "sdk.dartaotruntime" not in producer_tools:
                self.fail("V", "the native hooks kernel must declare dartaotruntime as a tool")
            if "--packages=org-dartlang-root:///" not in producer_arguments or "sdk.tools_package_config.path" not in producer_arguments:
                self.fail("V", "the native hooks kernel must compile with its tools package config")
            if not _blocks_network(producer_action):
                self.fail("V", "the native hooks kernel action must block network access")
        hooks = _function(tree, "_standalone_native_hooks")
        hooks_action = _action_call(hooks, "run_shell") if hooks else None
        if hooks_action is None or _keyword_string(hooks_action, "mnemonic") != "FlutterStandaloneHooks":
            self.fail("V", "the standalone native hooks action must exist")
        else:
            if not _blocks_network(hooks_action):
                self.fail("V", "the standalone native hooks action must block network access")
            arguments = ast.unparse(_keyword(hooks_action, "arguments"))
            inputs = ast.unparse(_keyword(hooks_action, "inputs"))
            command = _keyword_string(hooks_action, "command") or ""
            if "toolchain.dart.path" not in arguments or "runner_kernel" not in inputs:
                self.fail("V", "the standalone native hooks action must declare and launch the kernel with provisioned Dart")
            if "hook_outputs.manifest" not in inputs:
                self.fail("V", "the standalone native hooks action must declare its native manifest")
            if "--packages" in ast.unparse(hooks):
                self.fail("V", "the standalone native hooks launcher must not pass --packages")
            if "toolchain.dart_sdk_files" not in inputs or "toolchain.sdk_packages" not in inputs:
                self.fail("V", "the standalone native hooks action must declare SDK inputs")
            if "toolchain.tools_packages" in inputs or "tools_package_config" in inputs:
                self.fail("V", "the standalone native hooks action must not declare tools-hub inputs")
            if "export PATH=/usr/bin:/bin" not in command:
                self.fail("V", "the standalone native hooks action must pin PATH")
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and (_call_path(node) or [])[:2] == ["ctx", "actions"] and any(
                keyword.arg in ("env", "use_default_shell_env") for keyword in node.keywords
            ):
                self.fail("V", "standalone actions must not inherit the host environment")
            text = _string(node)
            if text is not None and (_HOST_PATH.search(text) or "PUB_CACHE" in text or text.startswith("--sksl") or text.startswith("--runtime-stage")):
                self.fail("V", "standalone_asset_actions.bzl must not name a host path, the pub cache or a platform shader flag: {}".format(text))


_HOST_PATH = re.compile(r"(?<![\w.])/(?:Users|home|opt)/|/private/(?:var|tmp)/")
_ABSOLUTE_PATH = re.compile(r"(?<![\w.:/-])/(?!/)[^\s\"'<>|;&]*")


def _has_absolute_string(node):
    return any(
        isinstance(child, ast.Constant)
        and isinstance(child.value, str)
        and _ABSOLUTE_PATH.search(child.value)
        for child in ast.walk(node)
    )


def _scratch_directory(node, basename):
    return (
        isinstance(node, ast.BinOp)
        and isinstance(node.op, ast.Div)
        and _name(node.left) == "root"
        and _string(node.right) == basename
    )


def _environment_uses_scratch(node, key, variable):
    if not isinstance(node, ast.Dict):
        return False
    for item_key, value in zip(node.keys, node.values):
        if _string(item_key) != key:
            continue
        return (
            isinstance(value, ast.Call)
            and _name(value.func) == "str"
            and len(value.args) == 1
            and _name(value.args[0]) == variable
        )
    return False



_HUB_TARGETS = (
    ("workspace", "core", "pub_lock"),
    ("generated_plugin_registrant", "android_inputs", "plugins"),
    ("flutter_native_files_by_abi", "android_inputs", "plugins"),
)


def _assigned_values(node, name):
    """Every value bound to `name` under `node`, by plain or augmented assignment."""
    values = []
    for child in ast.walk(node):
        if isinstance(child, ast.Assign) and any(_name(target) == name for target in child.targets):
            values.append(child.value)
        elif isinstance(child, ast.AugAssign) and _name(child.target) == name:
            values.append(child.value)
    return values


def _any_contains_name(nodes, name):
    return any(_contains_name(node, name) for node in nodes)


def _any_contains_attr(nodes, path):
    return any(_contains_attr(node, path) for node in nodes)


def _returns_registrant_format(function):
    for node in ast.walk(function):
        if (
            isinstance(node, ast.Return)
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Attribute)
            and node.value.func.attr == "format"
            and _name(node.value.func.value) == "_DART_REGISTRANT_TEMPLATE"
        ):
            return True
    return False



def _file_contract(name):
    return {
        "repo": "A",
        "defs": "B",
        "android": "E",
        "android_defs": "B",
        "android_app": "SDK",
        "compile_sdk": "SDK",
        "plugins": "F",
        "ndk": "G",
        "test": "I",
        "device_test": "R",
        "test_driver": "I",
        "debug_core": "S",
        "core": "K",
        "android_inputs": "L",
        "apk_check": "M",
        "dart_registrant": "N",
        "pub_lock": "O",
        "pub_workspace": "O",
        "android_integration_test": "T",
        "composition": "U",
        "standalone": "V",
    }[name]


def _string(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _name(node):
    return node.id if isinstance(node, ast.Name) else None


def _attr_path(node):
    if isinstance(node, ast.Name):
        return [node.id]
    if isinstance(node, ast.Attribute):
        prefix = _attr_path(node.value)
        return prefix + [node.attr] if prefix else None
    return None


def _call_path(node):
    return _attr_path(node.func) if isinstance(node, ast.Call) else None


def _function(tree, name):
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    return None


def _assignments(node):
    result = {}
    for child in ast.walk(node):
        if isinstance(child, ast.Assign):
            for target in child.targets:
                if isinstance(target, ast.Name):
                    result[target.id] = child.value
        elif isinstance(child, ast.AnnAssign) and isinstance(child.target, ast.Name):
            result[child.target.id] = child.value
    return result


def _named_value(node, name):
    return _assignments(node).get(name)


def _named_call(tree, name):
    value = _named_value(tree, name)
    return value if isinstance(value, ast.Call) else None


def _keyword(call, name):
    if not isinstance(call, ast.Call):
        return None
    for keyword in call.keywords:
        if keyword.arg == name:
            return keyword.value
    return None


def _keyword_string(call, name):
    return _string(_keyword(call, name))


def _string_list(node):
    if not isinstance(node, (ast.List, ast.Tuple)):
        return None
    values = []
    for element in node.elts:
        value = _string(element)
        if value is None:
            return None
        values.append(value)
    return values


def _string_dict(node):
    if not isinstance(node, ast.Dict):
        return None
    result = {}
    for key, value in zip(node.keys, node.values):
        key_value = _string(key)
        value_value = _string(value)
        if key_value is None or value_value is None:
            return None
        result[key_value] = value_value
    return result


def _contains_attr(node, path):
    if node is None:
        return False
    return any(_attr_path(child) == path for child in ast.walk(node))


def _contains_name(node, name):
    return node is not None and any(isinstance(child, ast.Name) and child.id == name for child in ast.walk(node))


def _contains_string(node, value):
    return any(isinstance(child, ast.Constant) and child.value == value for child in ast.walk(node))


def _blocks_network(action):
    requirements = _keyword(action, "execution_requirements")
    return requirements is not None and _contains_string(requirements, "block-network")


def _contains_string_part(node, part):
    return any(
        isinstance(child, ast.Constant) and isinstance(child.value, str) and part in child.value
        for child in ast.walk(node)
    )


def _action_call(function, action_name):
    for node in ast.walk(function):
        if isinstance(node, ast.Call) and _call_path(node) == ["ctx", "actions", action_name]:
            return node
    return None


def _rule_decl(tree, rule_name):
    value = _named_value(tree, rule_name)
    return value if isinstance(value, ast.Call) and _call_path(value) == ["rule"] else None

def _rule_has_attr(tree, rule_name, attr_name):
    rule = _rule_decl(tree, rule_name)
    if rule is None:
        return False
    attrs = _keyword(rule, "attrs")
    return (
        isinstance(attrs, ast.Dict)
        and any(_string(key) == attr_name for key in attrs.keys)
    )


def _rule_uses_toolchain(tree, rule_name, toolchain = "//flutter/private:flutter_toolchain_type"):
    rule = _rule_decl(tree, rule_name)
    return (
        rule is not None
        and toolchain in _string_list(_keyword(rule, "toolchains"))
    )


def _rule_attr_default(tree, rule_name, attr_name, expected):
    rule = _rule_decl(tree, rule_name)
    if rule is None:
        return False
    attrs = _keyword(rule, "attrs")
    if not isinstance(attrs, ast.Dict):
        return False
    for key, value in zip(attrs.keys, attrs.values):
        if _string(key) != attr_name or not isinstance(value, ast.Call):
            continue
        default = _keyword(value, "default")
        return _string(default) == expected
    return False


def _rule_attr_mandatory_string(tree, rule_name, attr_name):
    rule = _named_call(tree, rule_name)
    if rule is None or _call_path(rule) != ["repository_rule"]:
        return False
    attrs = _keyword(rule, "attrs")
    if not isinstance(attrs, ast.Dict):
        return False
    for key, value in zip(attrs.keys, attrs.values):
        if _string(key) == attr_name and isinstance(value, ast.Call):
            mandatory = _keyword(value, "mandatory")
            return isinstance(mandatory, ast.Constant) and mandatory.value is True
    return False


def _keyword_is_name(call, keyword, name):
    return _name(_keyword(call, keyword)) == name
def _keyword_is_call(call, keyword, name):
    return _call_path(_keyword(call, keyword)) == [name]


def _canonical_ndk_label(function):
    expected = "@androidndk_cmake//:ndk_source_properties"
    for node in ast.walk(function):
        if not isinstance(node, ast.Call) or _call_path(node) != ["str"]:
            continue
        if len(node.args) != 1 or not isinstance(node.args[0], ast.Call):
            continue
        label = node.args[0]
        if _call_path(label) == ["Label"] and len(label.args) == 1 and _string(label.args[0]) == expected:
            return True
    return False



def _has_call(node, function_name, args=None):
    for child in ast.walk(node):
        if not isinstance(child, ast.Call) or _call_path(child) != [function_name]:
            continue
        if args is None or [_name(arg) for arg in child.args] == args:
            return True
    return False


def _has_call_with_string(node, path, text):
    for child in ast.walk(node):
        if not isinstance(child, ast.Call) or _call_path(child) != path:
            continue
        for argument in child.args:
            if _string(argument) == text:
                return True
            formatted = _formatted_template(argument)
            if formatted is not None and text in formatted:
                return True
    return False


def _has_name_attr(node, name, attr):
    return any(
        isinstance(child, ast.Attribute)
        and child.attr == attr
        and _name(child.value) == name
        for child in ast.walk(node)
    )


def _returns_platform_attr(function):
    for node in ast.walk(function):
        if not isinstance(node, ast.Return) or not isinstance(node.value, ast.Dict):
            continue
        for key, value in zip(node.value.keys, node.value.values):
            if _string(key) == "//command_line_option:platforms":
                if isinstance(value, ast.List) and len(value.elts) == 1 and _attr_path(value.elts[0]) == ["attr", "platform"]:
                    return True
    return False


def _formatted_template(node):
    if isinstance(node, ast.Constant):
        return _string(node)
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "format"
    ):
        return _string(node.func.value)
    return None


def _staged_command(tree):
    staging = _function(tree, "_stage_flutter_assets")
    if staging is None:
        return None
    return _formatted_template(_named_value(staging, "command"))


def _command_templates(node, tree):
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _command_templates(node.left, tree) + _command_templates(node.right, tree)
    if isinstance(node, ast.Attribute) and node.attr == "command":
        staged = _staged_command(tree)
        return [] if staged is None else [staged]
    text = _formatted_template(node)
    return [] if text is None else [text]


def _action_regions(name, tree):
    regions = []
    for function in ast.walk(tree):
        if not isinstance(function, ast.FunctionDef):
            continue
        for node in ast.walk(function):
            if isinstance(node, ast.Call) and _call_path(node) in (
                ["ctx", "actions", "run"],
                ["ctx", "actions", "run_shell"],
            ):
                command = _keyword(node, "command")
                if isinstance(command, ast.Name):
                    command = _named_value(function, command.id) or _named_value(tree, command.id)
                regions.extend((name, text) for text in _command_templates(command, tree))
    if name == "defs":
        command = _staged_command(tree)
        if command is not None:
            regions.append((name, command))
        bundle = _function(tree, "_bundle_command")
        if bundle is not None:
            for node in ast.walk(bundle):
                if isinstance(node, ast.Call):
                    text = _formatted_template(node)
                    if text is not None:
                        regions.append((name, text))
    if name == "plugins":
        template = _string(_named_value(tree, "_NATIVE_ABI_TEMPLATE"))
        if template is not None:
            regions.append((name, template))
    return regions


def _driver_environment_is_removal_only(source):
    tree = ast.parse(source)
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    if any(
        (isinstance(node, ast.keyword) and node.arg == "environ")
        or (isinstance(node, ast.Attribute) and node.attr == "getenv")
        for node in ast.walk(tree)
    ):
        return False
    accesses = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Attribute) and node.attr == "environ"
    ]
    removals = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.DictComp) or len(node.generators) != 1:
            continue
        generator = node.generators[0]
        iterator = generator.iter
        if not (
            isinstance(node.key, ast.Name) and node.key.id == "name"
            and isinstance(node.value, ast.Constant) and node.value.value is None
            and isinstance(generator.target, ast.Name) and generator.target.id == "name"
            and isinstance(iterator, ast.Attribute) and iterator.attr == "environ"
            and isinstance(iterator.value, ast.Attribute) and iterator.value.attr == "os"
            and isinstance(iterator.value.value, ast.Name) and iterator.value.value.id == "rctx"
        ):
            continue
        keyword = parents.get(node)
        call = parents.get(keyword) if isinstance(keyword, ast.keyword) else None
        if (
            isinstance(keyword, ast.keyword) and keyword.arg == "environment"
            and isinstance(call, ast.Call) and _call_path(call) == ["rctx", "execute"]
        ):
            removals.append(iterator)
    return not accesses or (len(accesses) == len(removals) == 1)


def _environment_guard_selftest():
    allowed = "rctx.execute([], environment = {name: None for name in rctx.os.environ})"
    captured = 'rctx.execute([], environment = {"HOME": rctx.os.environ["HOME"]})'
    if not _driver_environment_is_removal_only(allowed):
        raise AssertionError("environment-removal compile check was rejected")
    if _driver_environment_is_removal_only(captured):
        raise AssertionError("captured host environment was accepted")
    unrelated = """rctx.execute([], environment = {name: None for name in rctx.os.environ})
value = rctx.os.environ.get("HOME")"""
    if _driver_environment_is_removal_only(unrelated):
        raise AssertionError("environment value read beside removal was accepted")
    for capture in ('home = rctx.getenv("HOME")', 'repository_rule(implementation = _impl, environ = ["HOME"])'):
        if _driver_environment_is_removal_only(allowed + "\n" + capture):
            raise AssertionError("captured host environment was accepted: " + capture)


def _private_label_selftest():
    _environment_guard_selftest()
    cases = (
        '@rules_flutter_core//flutter/private:target',
        '@rules_flutter_core//flutter/private/subpackage:target',
        '@@rules_flutter_core+//flutter/private:target',
    )
    if not all(_CORE_PRIVATE_LABEL.search(case) for case in cases):
        raise AssertionError("core-private label matcher missed a supported label spelling")


def main(argv=None):
    _private_label_selftest()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=None, help="core module root; enables the core contracts")
    parser.add_argument("--android-root", type=Path, default=None, help="rules_flutter_android root; enables the Android contracts")
    args = parser.parse_args(argv)
    if args.root is None and args.android_root is None:
        parser.error("pass --root (core module) and/or --android-root (helper module)")
    failures = Checker(args.root, args.android_root).run()
    if failures:
        print("\n".join(failures), file=sys.stderr)
        return 1
    print("OK: key portability contracts A-V hold")
    return 0


if __name__ == "__main__":
    sys.exit(main())
