"""Recipe declaring that the checked Android hook emits no native library."""

load("@rules_flutter_android//flutter:defs.bzl", "flutter_native_contribution")

_CHECKED_VERSION = "9.5.0"

def objective_c_recipe(name, info):
    if info.version != _CHECKED_VERSION:
        fail("objective_c empty recipe checked {}, resolved {}".format(_CHECKED_VERSION, info.version))
    flutter_native_contribution(
        name = name + "_flutter_native",
        libraries = {},
        empty = True,
    )
    native.filegroup(name = name, srcs = [])
