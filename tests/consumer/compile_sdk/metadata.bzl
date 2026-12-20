"""Metadata for checked-in Android plugin packages."""

def _metadata_impl(ctx):
    plugins = []
    packages = []
    for name, marker, package, dependencies in [
        ("sdk_fixture_kotlin", ctx.attr.kotlin, "probe.kotlin", []),
        ("sdk_fixture_java", ctx.attr.java, "probe.java", ["sdk_fixture_kotlin"]),
    ]:
        plugins.append({"name": name, "native_build": True, "dependencies": dependencies, "direct": True, "dev_dependency": False, "implements": "", "default_package": None, "package": package, "plugin_class": "Probe"})
        directory = marker.package + "/" + marker.name.rpartition("/")[0]
        packages.append({"name": name, "rootUri": "../../" + directory + "/", "packageUri": "lib/", "languageVersion": "3.0"})
    ctx.file("plugins_metadata.json", json.encode({"plugins": {"android": plugins}}))
    ctx.file("package_config.json", json.encode({"configVersion": 2, "packages": packages}))
    ctx.file("BUILD.bazel", "exports_files([\"plugins_metadata.json\", \"package_config.json\"])\n")

sdk_fixture_metadata = repository_rule(
    implementation = _metadata_impl,
    attrs = {
        "kotlin": attr.label(allow_single_file = True, mandatory = True),
        "java": attr.label(allow_single_file = True, mandatory = True),
    },
)
