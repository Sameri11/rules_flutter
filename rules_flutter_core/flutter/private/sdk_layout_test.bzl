"""Tests for deterministic Flutter SDK layout generation."""

load("@bazel_skylib//lib:unittest.bzl", "asserts", "unittest")
load(":sdk_layout.bzl", "sdk_layout", "sdk_package_roots")

visibility(["//flutter", "//flutter:__subpackages__"])

def _layout_is_deterministic_impl(ctx):
    env = unittest.begin(ctx)
    sorted_layout = sdk_layout(
        ["packages", "README.md", "bin", "LICENSE"],
        ["flutter", "ztool", "cache", "atool"],
        ["flutter_tools", "z_package", "a_package"],
        ["ztool", "atool"],
        "linux-x64",
        ["ios-usb", "ios-usb-release"],
        ["stamp-z", "stamp-a"],
    )
    shuffled_layout = sdk_layout(
        ["LICENSE", "bin", "packages", "README.md"],
        ["atool", "cache", "ztool", "flutter"],
        ["a_package", "z_package", "flutter_tools"],
        ["atool", "ztool"],
        "linux-x64",
        ["ios-usb", "ios-usb-release"],
        ["stamp-z", "stamp-a"],
    )
    asserts.equals(env, sorted_layout, shuffled_layout)
    asserts.equals(env, [
        {"destination": "framework", "source": "framework_source"},
        {"destination": "LICENSE", "source": "framework_source/LICENSE"},
        {"destination": "README.md", "source": "framework_source/README.md"},
        {"destination": "bin/atool", "source": "framework_source/bin/atool"},
        {"destination": "bin/ztool", "source": "framework_source/bin/ztool"},
        {"destination": "packages/a_package", "source": "framework_source/packages/a_package"},
        {"destination": "packages/z_package", "source": "framework_source/packages/z_package"},
        {"destination": "packages/flutter_tools/atool", "source": "framework_source/packages/flutter_tools/atool"},
        {"destination": "packages/flutter_tools/ztool", "source": "framework_source/packages/flutter_tools/ztool"},
    ], sorted_layout[:9])
    asserts.equals(env, ["packages/a_package", "packages/z_package"], sdk_package_roots(["z_package", "a_package"]))
    return unittest.end(env)

_layout_is_deterministic_test = unittest.make(_layout_is_deterministic_impl)

def sdk_layout_test_suite(name):
    unittest.suite(name, _layout_is_deterministic_test)
