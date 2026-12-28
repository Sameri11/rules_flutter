"""Lazily records the test-driver SDK archive digest."""

load(":test_kernel_driver.bzl", "REMEDIES", "test_kernel_driver_check", "test_kernel_driver_sources")

def _impl(module_ctx):
    tags = []
    for module in module_ctx.modules:
        tags.extend(module.tags.src)
    if len(tags) > 1:
        fail("Declare test_driver_archive_pin.src once.")
    if not tags:
        return module_ctx.extension_metadata(reproducible = True)

    tag = tags[0]
    digest = ""
    revision = ""

    # A recorded pin needs no file of the SDK, so the download does not wait for it.
    # test_kernel_driver_check compares the revision with the SDK's.
    selected = module_ctx.read(tag.selected_version).strip()
    pin = module_ctx.facts.get(selected, {}) if selected else {}
    if pin.get("sdk_sha256") and pin.get("dart_revision"):
        return _repos(module_ctx, tag, pin["dart_revision"], pin["sdk_sha256"], {selected: pin})

    # The stub of a missing or unsupported SDK has no files, and the toolchain reports why when it
    # is used. The lock keeps its pin: another host may have written it.
    module_ctx.watch(tag.sdk_revision)
    if module_ctx.path(tag.sdk_revision).exists:
        revision = module_ctx.read(tag.sdk_revision).strip()
        if len(revision) != 40 or revision.strip("0123456789abcdef"):
            fail("test_kernel_driver: the Flutter SDK's Dart revision is not a commit id: {}".format(repr(revision)))
        version = json.decode(module_ctx.read(tag.version_file))["frameworkVersion"]
        digest = module_ctx.facts.get(version, {}).get("sdk_sha256", "")
        facts = {version: {"dart_revision": revision, "sdk_sha256": digest}}
        if not digest:
            url = "https://github.com/dart-lang/sdk/archive/{}.tar.gz".format(revision)
            result = module_ctx.download(url = url, output = "sdk.tar.gz", allow_fail = True)
            if not result.success:
                fail("test_kernel_driver: cannot download {}; any download warning above has the cause. {}".format(url, REMEDIES))
            digest = result.sha256
            facts = {version: {"dart_revision": revision, "sdk_sha256": digest}}
    else:
        version = module_ctx.read(tag.unavailable_version)
        existing = module_ctx.facts.get(version)
        facts = {version: existing} if existing else {}
    return _repos(module_ctx, tag, revision, digest, facts)

def _repos(module_ctx, tag, revision, digest, facts):
    test_kernel_driver_sources(
        name = tag.name,
        driver_source = tag.driver_source,
        lock = tag.lock,
        revision = revision,
        sdk_sha256 = digest,
    )
    test_kernel_driver_check(
        name = tag.check_name,
        driver_source = Label("@{}//:driver.dart".format(tag.name)),
        sources = Label("@{}//:srcs".format(tag.name)),
        package_config = Label("@{}//:package_config.json".format(tag.name)),
        lock = tag.lock,
        revision = revision,
        sdk_revision = tag.sdk_revision,
        sdk_sha256 = digest,
        dartaotruntime = tag.dartaotruntime,
        frontend_server = tag.frontend_server,
        vm_platform = tag.vm_platform,
    )
    return module_ctx.extension_metadata(
        reproducible = True,
        facts = facts,
    )

_src = tag_class(attrs = {
    "name": attr.string(default = "test_kernel_driver_src"),
    "driver_source": attr.label(mandatory = True),
    "check_name": attr.string(default = "test_kernel_driver_check"),
    "dartaotruntime": attr.label(mandatory = True),
    "frontend_server": attr.label(mandatory = True),
    "lock": attr.label(mandatory = True),
    "sdk_revision": attr.label(mandatory = True),
    "selected_version": attr.label(mandatory = True),
    "unavailable_version": attr.label(mandatory = True),
    "vm_platform": attr.label(mandatory = True),
    "version_file": attr.label(mandatory = True),
})

test_driver_archive_pin = module_extension(
    implementation = _impl,
    tag_classes = {"src": _src},
)
