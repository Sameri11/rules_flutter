"""Builds the ordered symlink layout for a provisioned Flutter SDK."""

visibility(["//flutter", "//flutter:__subpackages__"])

def sdk_layout(framework_names, bin_names, package_names, flutter_tools_names, engine_host_dir, ios_usb_names, cache_stamps):
    """Returns the SDK symlink entries in deterministic directory order.

    Args:
      framework_names: framework root entries.
      bin_names: framework bin entries.
      package_names: framework package entries.
      flutter_tools_names: flutter_tools package entries.
      engine_host_dir: pinned engine host directory.
      ios_usb_names: pinned iOS USB artifacts.
      cache_stamps: generated cache stamp names.

    Returns:
      Ordered SDK symlink entries.
    """
    layout = []

    def add_layout(destination, source):
        layout.append({"destination": destination, "source": source})

    add_layout("framework", "framework_source")
    for name in sorted(framework_names):
        if name != "bin" and name != "packages":
            add_layout(name, "framework_source/" + name)
    for name in sorted(bin_names):
        if name not in ("cache", "flutter"):
            add_layout("bin/" + name, "framework_source/bin/" + name)
    for name in sorted(package_names):
        if name != "flutter_tools":
            add_layout("packages/" + name, "framework_source/packages/" + name)
    for name in sorted(flutter_tools_names):
        add_layout("packages/flutter_tools/" + name, "framework_source/packages/flutter_tools/" + name)
    for destination, source in [
        ("bin/cache/dart-sdk", "dart-sdk/dart-sdk"),
        ("dart-sdk", "dart-sdk/dart-sdk"),
        ("bin/cache/artifacts/engine/common/flutter_patched_sdk", "flutter_patched_sdk/flutter_patched_sdk"),
        ("bin/cache/artifacts/engine/common/flutter_patched_sdk_product", "flutter_patched_sdk_product/flutter_patched_sdk_product"),
        ("bin/cache/artifacts/engine/" + engine_host_dir, "host_artifacts"),
        ("bin/cache/pkg/sky_engine", "sky_engine/sky_engine"),
        ("bin/cache/pkg/flutter_gpu", "flutter_gpu"),
        ("bin/cache/artifacts/material_fonts", "material_fonts"),
        ("bin/cache/engine_stamp.json", "engine_stamp.json"),
        ("vm_isolate_snapshot.bin", "host_artifacts/vm_isolate_snapshot.bin"),
        ("isolate_snapshot.bin", "host_artifacts/isolate_snapshot.bin"),
        ("flutter_tester", "host_artifacts/flutter_tester"),
        ("icudtl.dat", "host_artifacts/icudtl.dat"),
        ("impellerc", "host_artifacts/impellerc"),
        ("bin/cache/artifacts/gradle_wrapper", "gradle_wrapper"),
    ]:
        add_layout(destination, source)
    for artifact in ios_usb_names:
        add_layout("bin/cache/artifacts/" + artifact, "ios_usb_" + artifact)
        add_layout("bin/cache/" + artifact + ".stamp", "generated/" + artifact + ".stamp")
    for name in ("engine.stamp", "engine_stamp.stamp", "flutter_sdk.stamp", "font-subset.stamp"):
        add_layout("bin/cache/" + name, "generated/" + name)
    for name in cache_stamps:
        add_layout("bin/cache/" + name, "generated/cache_entries/" + name)
    add_layout("bin/cache/material_fonts.stamp", "generated/material_fonts.stamp")
    add_layout("bin/cache/gradle_wrapper.stamp", "generated/gradle_wrapper.stamp")
    add_layout("bin/flutter", "generated/flutter")
    add_layout("bin/cache/engine.realm", "generated/engine.realm")
    return layout

def sdk_package_roots(package_names):
    return ["packages/" + name for name in sorted(package_names)]
