"""Public values consumed by Flutter applications and rule authors."""

load("@rules_flutter_android//flutter:abis.bzl", _ABIS = "ABIS", _ABI_PLATFORM_ATTRS = "ABI_PLATFORM_ATTRS")
load("@rules_flutter_android//flutter:composition.bzl", _EMBEDDING = "FLUTTER_EMBEDDING_ARTIFACTS")
load("@rules_flutter_android//flutter:defs.bzl", _ANDROID = "FLUTTER_ANDROID", _UNCOMPRESSED = "FLUTTER_DEBUG_UNCOMPRESSED_ASSETS")
load("@rules_flutter_core//flutter:modes.bzl", _MODES = "MODES")

#: Supported Android binary interfaces keyed by APK directory name.
ABIS = _ABIS

#: Attributes required by abi_from_platform.
ABI_PLATFORM_ATTRS = _ABI_PLATFORM_ATTRS

#: Android embedding dependencies.
FLUTTER_EMBEDDING_ARTIFACTS = _EMBEDDING

#: Android platform descriptor for flutter_core.
FLUTTER_ANDROID = _ANDROID

#: Bundle entries stored uncompressed in debug builds.
FLUTTER_DEBUG_UNCOMPRESSED_ASSETS = _UNCOMPRESSED

#: Flutter build modes.
MODES = _MODES
