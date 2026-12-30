"""pubspec.lock -> Bazel repositories: hosted and git packages, SDK packages, and package configs.

The `pub` module extension reads a consumer's `pubspec.lock` and creates

  * one repository per hosted package, downloaded through Bazel's downloader from
    `<server>/api/archives/<name>-<version>.tar.gz` and pinned to the sha256 the
    lock already records;
  * one repository per git package, fetched with host git at the lock's resolved-ref;
  * one hub repository per lock. Its files, all free of absolute paths:
      - `package_config.json`, rootUris relative to the hub directory. Kernel
        actions run in the execroot and load it as
        `org-dartlang-root:///external/<hub>/package_config.json`.
      - `project_package_config.json`, rootUris relative to `<project>/.dart_tool/`.
        `flutter build bundle` only reads `.dart_tool/package_config.json`, so the
        bundle action copies this one there inside its stage.
      - `package_graph.json`, the other file `flutter build bundle` reads there.
      - `plugins_metadata.json`, platform-specific plugin lists consumed by the corresponding plugin-project rules.
      - `dart_plugin_registrant.dart`, the Dart registrant over the same plugins.
      - filegroups `:lib` (every hosted and git package's packageUri tree and pubspec) and
        `:all` (every hosted and git package file, for the bundle), and `:test_deps` (the debug
        kernel of the direct packages; see dart_test_deps).

Nothing under ~/.pub-cache appears in any of it, and no rule reads
`flutter pub get`'s outputs (`.dart_tool/`, `.flutter-plugins-dependencies`):
hosted packages are sibling external repositories, SDK packages are directory
symlinks inside `@flutter_sdk` (repo.bzl), and the project and its path packages
are workspace directories. `flutter pub get` remains how a user updates
`pubspec.lock`; Bazel does not resolve versions.

Git packages use their locked resolved-ref as a commit pin and do not initialize
submodules. The generated package repositories are named `<hub>-<package>`.
"""

load(":dart_registrant.bzl", "render_dart_registrant")
load(":pub_lock_parser.bzl", "git_package_path_segments", "language_version", "native_hooks_supported", "pubspec_dart_plugins", "pubspec_dependencies", "pubspec_flutter_plugins", "pubspec_version", "pubspec_workspace", "resolve_lock")
load(":sdk_packages.bzl", "sdk_package_root")

def _pub_git_impl(rctx):
    """Fetch one locked git commit and expose only its package root."""
    rctx.execute(["git", "init", "_git"])
    rctx.execute(["git", "-C", "_git", "remote", "add", "origin", rctx.attr.url])
    fetch = rctx.execute(["git", "-C", "_git", "fetch", "--depth=1", "origin", rctx.attr.commit])
    if fetch.return_code:
        fetch = rctx.execute([
            "git",
            "-C",
            "_git",
            "fetch",
            "origin",
            "+refs/heads/*:refs/remotes/origin/*",
            "+refs/tags/*:refs/tags/*",
        ])
    if fetch.return_code:
        fail("pub git package {}: fetching {} at resolved-ref {} failed: {}".format(
            rctx.attr.package,
            rctx.attr.url,
            rctx.attr.commit,
            fetch.stderr.strip(),
        ))
    checkout = rctx.execute(["git", "-C", "_git", "checkout", "--detach", rctx.attr.commit])
    if checkout.return_code:
        fail("pub git package {}: fetching {} at resolved-ref {} failed: {}".format(
            rctx.attr.package,
            rctx.attr.url,
            rctx.attr.commit,
            checkout.stderr.strip(),
        ))

    package_segments = git_package_path_segments(rctx.attr.package, rctx.attr.path)
    package_root = rctx.path("_git/" + "/".join(package_segments))
    pubspec = package_root.get_child("pubspec.yaml")
    if not pubspec.exists:
        fail("pub git package {}: path {} has no pubspec.yaml".format(rctx.attr.package, rctx.attr.path))

    result = rctx.execute(["cp", "-R", str(package_root) + "/.", "."])
    if result.return_code:
        fail("pub git package {}: copying package path {} failed: {}".format(
            rctx.attr.package,
            rctx.attr.path,
            result.stderr.strip(),
        ))
    rctx.delete(".git")
    rctx.delete("_git")
    rctx.file("BUILD.bazel", rctx.attr.build_file_content)
    return rctx.repo_metadata(reproducible = True)

_pub_git = repository_rule(
    implementation = _pub_git_impl,
    doc = "A git package checked out at the commit recorded in pubspec.lock.",
    attrs = {
        "url": attr.string(mandatory = True),
        "commit": attr.string(mandatory = True),
        "path": attr.string(mandatory = True),
        "package": attr.string(mandatory = True),
        "build_file_content": attr.string(mandatory = True),
    },
)
visibility(["//flutter"])

def _pub_git_cache_impl(rctx):
    """Create a deterministic Pub cache from the lock's upstream Git commit."""
    init = rctx.execute(["git", "init", "--bare", "--template=/dev/null", ".pub_git_cache"])
    if init.return_code:
        fail("pub git package {}: creating cache failed: {}".format(rctx.attr.package, init.stderr.strip()))
    fetch = rctx.execute(["git", "--git-dir=.pub_git_cache", "fetch", "--no-tags", rctx.attr.url, rctx.attr.commit])
    if fetch.return_code:
        fetch = rctx.execute([
            "git",
            "--git-dir=.pub_git_cache",
            "fetch",
            "--no-tags",
            rctx.attr.url,
            "+refs/heads/*:refs/heads/*",
            "+refs/tags/*:refs/tags/*",
        ])
    if fetch.return_code:
        fail("pub git package {}: caching locked commit {} failed: {}".format(rctx.attr.package, rctx.attr.commit, fetch.stderr.strip()))
    update = rctx.execute(["git", "--git-dir=.pub_git_cache", "update-ref", "refs/heads/cache", rctx.attr.commit])
    if update.return_code:
        fail("pub git package {}: recording cached commit failed: {}".format(rctx.attr.package, update.stderr.strip()))
    rctx.execute(["git", "--git-dir=.pub_git_cache", "symbolic-ref", "HEAD", "refs/heads/cache"])
    refs = rctx.execute(["git", "--git-dir=.pub_git_cache", "for-each-ref", "--format=%(refname)"])
    if refs.return_code:
        fail("pub git package {}: listing cached refs failed: {}".format(rctx.attr.package, refs.stderr.strip()))
    for ref in refs.stdout.split("\n"):
        if ref and ref != "refs/heads/cache":
            rctx.execute(["git", "--git-dir=.pub_git_cache", "update-ref", "-d", ref])
    gc = rctx.execute(["git", "--git-dir=.pub_git_cache", "gc", "--prune=now", "--quiet"])
    if gc.return_code:
        fail("pub git package {}: pruning cached objects failed: {}".format(rctx.attr.package, gc.stderr.strip()))
    rctx.delete(".pub_git_cache/FETCH_HEAD")
    rctx.delete(".pub_git_cache/logs")
    rctx.delete(".pub_git_cache/hooks")
    rctx.delete(".pub_git_cache/objects/info/alternates")

    rctx.file("BUILD.bazel", rctx.attr.build_file_content)
    return rctx.repo_metadata(reproducible = True)

_pub_git_cache = repository_rule(
    implementation = _pub_git_cache_impl,
    doc = "A deterministic git cache seeded from one locked upstream commit.",
    attrs = {
        "url": attr.string(mandatory = True),
        "commit": attr.string(mandatory = True),
        "package": attr.string(mandatory = True),
        "build_file_content": attr.string(mandatory = True),
    },
)

# `lib` is the packageUri tree plus metadata: what a compile reads. `all` adds
# everything else (assets, LICENSE files) that `flutter build bundle` reads.
# glob() copes with the two hosted files that have spaces in their names.
_PACKAGE_BUILD = """package(default_visibility = ["//visibility:public"])

exports_files(["pubspec.yaml"])

filegroup(
    name = "lib",
    srcs = glob(["lib/**"], allow_empty = True) + ["pubspec.yaml"],
)

filegroup(
    name = "all",
    srcs = glob(["**"], exclude = [".git/**", "BUILD.bazel", "REPO.bazel", "MODULE.bazel", "WORKSPACE"]),
)
"""

_GIT_CACHE_BUILD = """package(default_visibility = ["//visibility:public"])

filegroup(
    name = "git_cache",
    srcs = glob([".pub_git_cache/**"], allow_empty = False),
)
"""

def _pub_archive_impl(rctx):
    # Not http_archive: some archives (hive_flutter-1.1.0) have zero padding after
    # the gzip stream, which Bazel's extractor rejects. Download stays
    # sha256-pinned; only the unpack is ours.
    #
    # `gzip -dc | tar -x` rather than `tar -xzf`: GNU tar fails such an archive
    # ("Child returned status 2", gzip's trailing-garbage warning), BSD tar does not.
    # The pipeline's status is tar's, so the warning is ignored and a corrupt stream
    # still fails in tar. The sha256 has been verified by then either way.
    rctx.download(url = rctx.attr.urls, output = "_pub_archive.tar.gz", sha256 = rctx.attr.sha256)
    result = rctx.execute(["sh", "-c", 'gzip -dc "$1" | tar -xf -', "sh", "_pub_archive.tar.gz"])
    if result.return_code:
        fail("pub archive {}: unpacking failed: {}".format(rctx.attr.name, result.stderr))
    rctx.delete("_pub_archive.tar.gz")
    rctx.file("BUILD.bazel", rctx.attr.build_file_content)

_pub_archive = repository_rule(
    implementation = _pub_archive_impl,
    doc = "A sha256-pinned hosted pub package archive, unpacked into the repository root.",
    attrs = {
        "urls": attr.string_list(mandatory = True),
        "sha256": attr.string(mandatory = True),
        "build_file_content": attr.string(mandatory = True),
    },
)

def _relpath(base, target):
    """`target` relative to directory `base`, both lists of path segments."""
    common = 0
    for i in range(min(len(base), len(target))):
        if base[i] != target[i]:
            break
        common += 1
    return "/".join([".."] * (len(base) - common) + target[common:])

def _segments(path):
    return [s for s in str(path).split("/") if s]

def _pubspec_path_dependencies(text):
    paths = []
    section = None
    package_indent = -1
    for raw in text.split("\n"):
        line = raw.rstrip()
        stripped = line.lstrip(" ")
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(stripped)
        if indent == 0:
            section = stripped[:-1] if stripped.endswith(":") else None
            package_indent = -1
        elif section in ["dependencies", "dev_dependencies", "dependency_overrides"]:
            if package_indent == -1 and stripped.endswith(":"):
                package_indent = indent
            elif indent <= package_indent:
                package_indent = indent if stripped.endswith(":") else -1
            elif stripped.startswith("path:"):
                path = stripped[len("path:"):].split("#")[0].strip().strip("\"'")
                if path:
                    paths.append(path)
    return paths

def _resolve_exec_segments(base, relative):
    resolved = list(base)
    floor = 2 if resolved and resolved[0] == "external" else 0
    for segment in relative.split("/"):
        if segment in ["", "."]:
            continue
        if segment == "..":
            if len(resolved) <= floor:
                return None
            resolved.pop()
        else:
            resolved.append(segment)
    return resolved

def execroot_package_segments(package_dir, repo_name, workspace_root, external_root):
    path_segments = _segments(package_dir)
    if repo_name:
        return ["external"] + path_segments[len(_segments(external_root)):]
    return path_segments[len(_segments(workspace_root)):]

def _test_deps_libraries(rctx, name, lib, sdk):
    """The `package:` libraries one direct package adds to the hub's test deps kernel.

    `<name>/<name>.dart` when the package has it. An SDK package without one (flutter
    has no lib/flutter.dart) contributes its top-level libraries, the ones a test
    imports. A pub package without one contributes nothing: its libraries compile per
    test.
    """
    if not lib.exists:
        return []
    if lib.get_child(name + ".dart").exists:
        return ["package:{0}/{0}.dart".format(name)]
    if not sdk:
        return []
    uris = []
    for f in sorted(lib.readdir(), key = str):
        if not f.basename.endswith(".dart"):
            continue
        if any([line.startswith("part of ") for line in rctx.read(f).split("\n")]):
            continue
        uris.append("package:{}/{}".format(name, f.basename))
    return uris

def _plugin_dependency_graph(entries, root_name, include_dev = False):
    deps = {name: pubspec_dependencies(entries[name]["pubspec"]) for name in entries}
    if include_dev:
        deps[root_name] = sorted(deps[root_name] + pubspec_dependencies(entries[root_name]["pubspec"], "dev_dependencies"))
    reached = {root_name: True}
    frontier = [root_name]
    for _ in range(len(entries)):
        nxt = []
        for name in frontier:
            for dep in deps[name]:
                if dep in entries and dep not in reached:
                    reached[dep] = True
                    nxt.append(dep)
        frontier = nxt
        if not frontier:
            break
    return deps, reached

def _plugins_metadata(entries, root_name, deps, reached, plugin_names = None):
    platform_plugins = {}
    implementing_plugins = {}
    implements_by_plugin = {}
    for name in sorted(entries.keys()):
        if name == root_name or (plugin_names != None and name not in plugin_names):
            continue
        implements, platforms = pubspec_flutter_plugins(entries[name]["pubspec"])
        implements_by_plugin[name] = implements
        for platform, info in platforms.items():
            if platform not in platform_plugins:
                platform_plugins[platform] = {}
                implementing_plugins[platform] = {}
            platform_plugins[platform][name] = info
            if info.get("pluginClass") or info.get("dartPluginClass") or info.get("ffiPlugin") == "true":
                implementing_plugins[platform][name] = True

    plugins = {}
    for platform, platform_plugins_for_os in platform_plugins.items():
        plugin_list = []
        for name in sorted(platform_plugins_for_os.keys()):
            info = platform_plugins_for_os[name]
            plugin_list.append({
                "name": name,
                "native_build": bool(info.get("pluginClass")) or info.get("ffiPlugin") == "true",
                "dependencies": [d for d in deps[name] if d in implementing_plugins[platform]],
                "direct": name in deps[root_name],
                "dev_dependency": name not in reached,
                "implements": implements_by_plugin[name] or "",
                "default_package": info.get("default_package"),
                "package": info.get("package"),
                "plugin_class": info.get("pluginClass"),
            })
        plugins[platform] = plugin_list
    return {"plugins": plugins}

def _plugin_target_suffix(package_path):
    return package_path.replace("_", "__").replace("/", "_s_").replace("-", "_h_")

def _workspace_plugin_files(rctx, entries, workspace_members, project_package):
    roots = [
        (member_name, _segments(project_package) + _segments(member_path))
        for member_name, member_path in workspace_members
    ]
    files = []
    member_configs = []
    for package_name, package_dir in roots:
        suffix = _plugin_target_suffix("/".join(package_dir))
        deps, debug_reached = _plugin_dependency_graph(entries, package_name, include_dev = True)
        _, release_reached = _plugin_dependency_graph(entries, package_name)
        metadata = _plugins_metadata(entries, package_name, deps, release_reached, plugin_names = debug_reached)
        member_configs.append({
            "name": package_name,
            "path": "/".join(package_dir),
            "suffix": suffix,
            "packages": sorted(debug_reached.keys()),
            "dev_packages": sorted([name for name in debug_reached if name not in release_reached]),
            "metadata": metadata,
        })
        debug_registrations = []
        release_registrations = []
        for name in sorted(entries.keys()):
            if name == package_name:
                continue
            registrations = pubspec_dart_plugins(entries[name]["pubspec"], name)
            if registrations and name in debug_reached:
                debug_registrations.append((name, registrations))
            if registrations and name in release_reached:
                release_registrations.append((name, registrations))
        debug_name = "dart_plugin_registrant_{}.dart".format(suffix)
        release_name = "dart_plugin_registrant_release_{}.dart".format(suffix)
        rctx.file(debug_name, render_dart_registrant(debug_registrations), executable = False)
        rctx.file(release_name, render_dart_registrant(release_registrations), executable = False)
        files.extend([debug_name, release_name])
    return files, member_configs

def _workspace_path_deps_files(rctx, entries, lock_paths, workspace_members, project_package):
    path_names = {package["name"]: package["path"] for package in lock_paths}
    path_names.update({name: path for name, path in workspace_members})
    files = []
    for member_name, member_path in workspace_members:
        _, reached = _plugin_dependency_graph(entries, member_name, include_dev = True)
        expected = [
            {"name": name, "path": path}
            for name, path in sorted(path_names.items())
            if name != member_name and name in reached
        ]
        filename = "path_deps_{}.json".format(_plugin_target_suffix("/".join(_segments(project_package) + _segments(member_path))))
        rctx.file(filename, json.encode_indent(expected, indent = "  ") + "\n")
        files.append(filename)
    return files

def _pub_hub_impl(rctx):
    lock_label = rctx.attr.lock
    if not rctx.path(rctx.attr.pubspec).exists:
        fail("pub hub {}: pubspec.yaml must sit beside {} (expected {})".format(rctx.attr.name, lock_label, rctx.attr.pubspec))

    lock = resolve_lock(rctx.read(rctx.attr.lock))
    project_dir = rctx.path(rctx.attr.lock).dirname

    hub_dir = rctx.path(".")
    external = _segments(hub_dir.dirname)

    # Every location below is an execroot-relative segment list. The execroot
    # sees the main repository at its root and any other repository under
    # `external/`, which is where the lock's directory sits in each case.
    workspace_root = rctx.workspace_root
    if lock_label.repo_name:
        workspace_root = hub_dir.dirname.dirname
    project = _segments(str(project_dir))[len(_segments(str(workspace_root))):]
    rctx.file("pubspec.lock", rctx.read(lock_label))
    rctx.file("lock_project_dir", "/".join(project))

    # Both config locations, as execroot-relative segment lists.
    hub_base = ["external", hub_dir.basename]
    project_base = project + [".dart_tool"]

    # name -> {"dir": execroot-relative segments, "root": package directory,
    #          "language": "3.4", "pubspec": text}
    entries = {}
    local_packages = {}

    for label, name in rctx.attr.hosted.items():
        text = rctx.read(label)
        entries[name] = {
            "dir": ["external"] + _segments(rctx.path(label).dirname)[len(external):],
            "root": rctx.path(label).dirname,
            "language": language_version(text),
            "pubspec": text,
        }

    for name in rctx.attr.sdk:
        # Convention, not a table: see sdk_packages.bzl. @flutter_sdk exposes every
        # package it finds, so a package it lacks is a lock/SDK mismatch.
        pubspec = rctx.path(Label("@flutter_sdk//:{}/pubspec.yaml".format(sdk_package_root(name))))
        if not pubspec.exists:
            fail(("pub hub {}: pubspec.lock names SDK package `{}`, but the Flutter SDK " +
                  "has no {}/pubspec.yaml. Run `bazel run @rules_flutter_core//flutter -- pub get` before building.").format(
                rctx.attr.name,
                name,
                sdk_package_root(name),
            ))
        text = rctx.read(pubspec)
        entries[name] = {
            "dir": ["external"] + _segments(pubspec.dirname)[len(external):],
            "root": pubspec.dirname,
            "language": language_version(text),
            "pubspec": text,
        }

    for package in lock["path"]:
        if rctx.attr.path_package_root:
            path_segs = []
            for seg in package["path"].split("/"):
                if seg in ["", "."]:
                    continue
                if seg == "..":
                    if not path_segs:
                        fail("pub hub {}: path package {} escapes the package root: {}".format(rctx.attr.name, package["name"], package["path"]))
                    path_segs.pop()
                else:
                    path_segs.append(seg)
            package_dir = rctx.path(rctx.attr.path_package_root).dirname.get_child(*path_segs)
            pubspec = package_dir.get_child("pubspec.yaml")
            dirsegs = execroot_package_segments(
                package_dir,
                rctx.attr.path_package_root.repo_name,
                rctx.workspace_root,
                hub_dir.dirname,
            )
        else:
            # `../app_store/x` relative to the project dir, normalized to a workspace-relative
            # segment list. A `..` may not climb above the lock's own repository: the
            # main repository's root, or `external/<repo>` for another module's lock,
            # whose parent is a sibling repository.
            floor = 2 if lock_label.repo_name else 0
            dirsegs = list(project)
            for seg in package["path"].split("/"):
                if seg in ["", "."]:
                    continue
                if seg == "..":
                    if len(dirsegs) <= floor:
                        fail("pub hub {}: path package {} escapes the workspace: {}".format(rctx.attr.name, package["name"], package["path"]))
                    dirsegs.pop()
                else:
                    dirsegs.append(seg)
            pubspec = workspace_root.get_child(*(dirsegs + ["pubspec.yaml"]))

        # Not a label (a path package may have no BUILD file): watched by path.
        rctx.watch(pubspec)
        local_packages[package["name"]] = True
        text = rctx.read(pubspec)
        entries[package["name"]] = {
            "dir": dirsegs,
            "root": pubspec.dirname,
            "language": language_version(text),
            "pubspec": text,
        }

    git_repo_labels = {name: label for label, name in rctx.attr.git.items()}
    for package in lock["git"]:
        name = package["name"]
        repo_label = git_repo_labels[name]
        repo_pubspec = rctx.path(repo_label)
        if not repo_pubspec.exists:
            fail("pub hub {}: git package repository {} has no pubspec.yaml".format(rctx.attr.lock_name, repo_label))
        text = rctx.read(repo_pubspec)
        entries[name] = {
            "dir": ["external", repo_label.repo_name],
            "root": repo_pubspec.dirname,
            "language": language_version(text),
            "pubspec": text,
        }
    root_pubspec = rctx.read(rctx.attr.pubspec)
    workspace_members = []
    workspace_paths = pubspec_workspace(root_pubspec)
    for member_path in workspace_paths:
        member_dir = project_dir.get_child(*_segments(member_path))
        member_pubspec = member_dir.get_child("pubspec.yaml")
        if not member_pubspec.exists:
            fail("pub hub {}: workspace member {} has no pubspec.yaml".format(rctx.attr.name, member_path))
        rctx.watch(member_pubspec)
        text = rctx.read(member_pubspec)
        name = _root_package_name(text)
        if name in entries:
            fail("pub hub {}: workspace member {} duplicates package name {}".format(rctx.attr.name, member_path, name))
        entry_dir = project + _segments(member_path)
        entries[name] = {
            "dir": entry_dir,
            "root": member_dir,
            "language": language_version(text),
            "pubspec": text,
        }
        workspace_members.append((name, member_path))
        local_packages[name] = True

    root_name = _root_package_name(root_pubspec)
    entries[root_name] = {"dir": project, "root": project_dir, "language": language_version(root_pubspec), "pubspec": root_pubspec}
    if not lock_label.repo_name:
        local_packages[root_name] = True

    expected = len(lock["hosted"]) + len(lock["git"]) + len(lock["sdk"]) + len(lock["path"]) + len(workspace_members)
    if len(entries) != expected + 1:
        fail("pub hub {}: {} package configs built for {} lock entries, {} workspace members, and the root".format(
            rctx.attr.name,
            len(entries),
            expected - len(workspace_members),
            len(workspace_members),
        ))

    configs = [
        ("package_config.json", hub_base),
        ("project_package_config.json", project_base),
    ]
    if rctx.attr.lock_name == "flutter_tools":
        sdk_repo = Label("@flutter_sdk//:pubspec.yaml").repo_name
        configs.append(("sdk_package_config.json", ["external", sdk_repo, "packages", "flutter_tools", ".dart_tool"]))
    for filename, base in configs:
        packages = []
        for name in sorted(entries.keys()):
            entry = entries[name]
            root = _relpath(base, entry["dir"])
            packages.append({
                "name": name,
                "rootUri": (root + "/") if root else "./",
                "packageUri": "lib/",
                "languageVersion": entry["language"],
            })
        rctx.file(filename, json.encode_indent({
            "configVersion": 2,
            "packages": packages,
            "generator": "rules_flutter pub_lock",
        }, indent = "  ") + "\n")

    # `flutter build bundle` also reads .dart_tool/package_graph.json (pub get's
    # other output). Everything in it is in each package's own pubspec.yaml.
    graph = []
    for name in sorted(entries.keys()):
        text = entries[name]["pubspec"]
        node = {"name": name, "version": pubspec_version(text), "dependencies": pubspec_dependencies(text)}
        if name == root_name:
            node["devDependencies"] = pubspec_dependencies(text, "dev_dependencies")
        graph.append(node)
    rctx.file("package_graph.json", json.encode_indent({
        "roots": [root_name],
        "packages": graph,
        "configVersion": 1,
    }, indent = "  ") + "\n")

    # Package locations are owned by package_config.json.
    deps, reached = _plugin_dependency_graph(entries, root_name)
    rctx.file("plugins_metadata.json", json.encode_indent(
        _plugins_metadata(entries, root_name, deps, reached),
        indent = "  ",
    ) + "\n")

    debug_registrations = []
    release_registrations = []
    for name in sorted(entries.keys()):
        if name == root_name:
            continue
        registrations = pubspec_dart_plugins(entries[name]["pubspec"], name)
        if registrations:
            debug_registrations.append((name, registrations))
            if name in reached:
                release_registrations.append((name, registrations))
    rctx.file("dart_plugin_registrant.dart", render_dart_registrant(debug_registrations), executable = False)
    rctx.file("dart_plugin_registrant_release.dart", render_dart_registrant(release_registrations), executable = False)
    workspace_plugin_files, workspace_member_configs = _workspace_plugin_files(rctx, entries, workspace_members, lock_label.package)
    rctx.file("workspace_members.json", json.encode_indent(workspace_member_configs, indent = "  ") + "\n")
    workspace_path_dep_files = _workspace_path_deps_files(rctx, entries, lock["path"], workspace_members, lock_label.package)

    package_repos = dict(rctx.attr.hosted)
    package_repos.update(rctx.attr.git)
    package_names = sorted(package_repos.values())
    repo_of = {name: label.repo_name for label, name in package_repos.items()}

    # package_config.json keeps :lib non-empty for an app with no hosted or git
    # dependency: a target with allow_files must produce a file.
    # buildifier: disable=canonical-repository
    lib_srcs = ['"@@{}//:lib"'.format(repo_of[n]) for n in package_names] + ['"package_config.json"']

    # buildifier: disable=canonical-repository
    all_srcs = ['"@@{}//:all"'.format(repo_of[n]) for n in package_names] + ['"package_graph.json"']
    generator_targets = ""
    if rctx.attr.lock_name == "flutter_tools":
        versions = {p["name"]: p["version"] for p in lock["hosted"] + lock["git"] + lock["sdk"] + lock["path"]}
        hooks_runner = versions.get("hooks_runner", "missing")
        code_assets = versions.get("code_assets", "missing")
        if native_hooks_supported(hooks_runner, code_assets):
            hooks_command = "touch $@"
        else:
            hooks_command = "echo 'Native assets on the standalone asset path need Flutter 3.50 or newer (found hooks_runner {} and code_assets {}). Upgrade Flutter or set experimental_standalone_assets = False.' >&2; exit 1".format(hooks_runner, code_assets)
        generator_targets = """genrule(
    name = "standalone_native_hooks_capability",
    outs = ["standalone_native_hooks_capability.ok"],
    cmd = {cmd},
)
""".format(cmd = repr(hooks_command))
        closure = {}
        pending = ["yaml", "path"]
        missing = []
        queued = {name: True for name in pending}
        for _ in range(2 * len(entries) + len(pending)):
            if not pending:
                break
            package = pending.pop()
            if package not in entries or package not in repo_of:
                missing.append(package)
                continue
            closure[package] = True
            for dependency in pubspec_dependencies(entries[package]["pubspec"]):
                if dependency not in queued:
                    queued[dependency] = True
                    pending.append(dependency)
        if missing:
            generator_targets += """genrule(
    name = "standalone_generator",
    outs = ["standalone_generator.missing"],
    cmd = {cmd},
)
""".format(cmd = repr("echo 'pub hub {}: the Flutter tools lock has no hosted package {}, which the standalone asset generator needs' >&2; exit 1".format(
                rctx.attr.name,
                ", ".join(sorted(missing)),
            )))
        else:
            generator_names = sorted(closure.keys())
            rctx.file("standalone_generator.packages.json", json.encode_indent({
                "configVersion": 2,
                "packages": [
                    {
                        "name": name,
                        "rootUri": _relpath(hub_base, entries[name]["dir"]) + "/",
                        "packageUri": "lib/",
                        "languageVersion": entries[name]["language"],
                    }
                    for name in generator_names
                ],
            }, indent = "  ") + "\n")

            # buildifier: disable=canonical-repository
            generator_srcs = ['"@@{}//:lib"'.format(repo_of[name]) for name in generator_names]
            generator_targets += """filegroup(
    name = "standalone_generator",
    srcs = ["standalone_generator.packages.json", {}],
)
""".format(", ".join(generator_srcs))

    # The test deps kernel's entrypoint: the `package:` libraries of every direct main
    # and dev package, minus test_deps_exclude. Path packages stay out: they compile
    # per test, with the app's own sources.
    known = {p["name"]: True for p in lock["hosted"] + lock["git"] + lock["sdk"] + lock["path"]}
    for name in rctx.attr.test_deps_exclude:
        if name not in known:
            fail("pub.lock hub {}: test_deps_exclude names {}, which pubspec.lock does not contain".format(rctx.attr.lock_name, repr(name)))
    excluded = {name: True for name in rctx.attr.test_deps_exclude}
    package_label = {name: label for label, name in package_repos.items()}
    libraries = {}
    direct = []
    for package in lock["hosted"] + lock["git"]:
        name = package["name"]
        if package["direct"] and name not in excluded:
            direct.append(name)
            lib = rctx.path(package_label[name]).dirname.get_child("lib")
            for uri in _test_deps_libraries(rctx, name, lib, sdk = False):
                libraries[uri] = True
    for package in lock["sdk"]:
        name = package["name"]
        if package["direct"] and name not in excluded:
            direct.append(name)
            pubspec = rctx.path(Label("@flutter_sdk//:{}/pubspec.yaml".format(sdk_package_root(name))))
            for uri in _test_deps_libraries(rctx, name, pubspec.dirname.get_child("lib"), sdk = True):
                libraries[uri] = True
    root_path_deps = [
        {"name": package["name"], "path": package["path"]}
        for package in lock["path"]
    ]
    rctx.file("path_deps_root.json", json.encode_indent(root_path_deps, indent = "  ") + "\n")

    validation_names = {root_name: True}
    validation_names.update({name: True for name, _ in workspace_members})
    for package in lock["path"]:
        validation_names[package["name"]] = True
    manifest_exec_paths = {}
    manifest_queue = []
    known_manifest_dirs = {}
    for name in sorted(validation_names.keys()):
        entry = entries[name]
        filename = "validation_manifests/pubspec.yaml" if name == root_name else "validation_manifests/declared/{}/pubspec.yaml".format(len(manifest_exec_paths))
        rctx.file(filename, entry["pubspec"])
        manifest_dir = entry["dir"]
        if lock_label.repo_name and (not manifest_dir or manifest_dir[0] != "external"):
            manifest_dir = ["external", lock_label.repo_name] + manifest_dir
        exec_dir = "/".join(manifest_dir)
        manifest_exec_paths["external/" + rctx.attr.name + "/" + filename] = (exec_dir + "/" if exec_dir else "") + "pubspec.yaml"
        if exec_dir not in known_manifest_dirs:
            known_manifest_dirs[exec_dir] = True
            manifest_queue.append(struct(dir = entry["root"], exec_dir = manifest_dir, text = entry["pubspec"]))

    reachable_manifests = []
    for entry in manifest_queue:
        for relative in _pubspec_path_dependencies(entry.text):
            if relative.startswith("/"):
                continue
            package_dir = entry.dir
            for segment in relative.split("/"):
                if segment in ["", "."]:
                    continue
                if segment == "..":
                    package_dir = package_dir.dirname
                else:
                    package_dir = package_dir.get_child(segment)
            exec_dir = _resolve_exec_segments(entry.exec_dir, relative)
            if exec_dir == None:
                continue
            exec_key = "/".join(exec_dir)
            if exec_key in known_manifest_dirs:
                continue
            pubspec = package_dir.get_child("pubspec.yaml")
            if not pubspec.exists:
                continue
            rctx.watch(pubspec)
            reachable_manifests.append(struct(dir = package_dir, exec_dir = exec_dir, text = rctx.read(pubspec)))
            known_manifest_dirs[exec_key] = True
    for entry in reachable_manifests:
        filename = "validation_manifests/reachable/{}/pubspec.yaml".format(len(manifest_exec_paths))
        rctx.file(filename, entry.text)
        manifest_exec_paths["external/" + rctx.attr.name + "/" + filename] = "/".join(entry.exec_dir + ["pubspec.yaml"])
    rctx.file("validation_manifest_exec_paths.json", json.encode(manifest_exec_paths) + "\n")

    package_dirs = {
        name: "/".join(entries[name]["dir"])
        for name in sorted(reached.keys())
    }
    package_dirs_src = ", ".join(["{}: {}".format(repr(name), repr(path)) for name, path in package_dirs.items()])
    hook_packages = []
    link_hook_packages = []
    link_hook_closures = {}
    for name in sorted(reached.keys()):
        hook_files = [entries[name]["root"].get_child("hook", hook_file) for hook_file in ("build.dart", "link.dart")]
        if name in local_packages:
            for hook_file in hook_files:
                rctx.watch(hook_file)
        if [hook_file for hook_file in hook_files if hook_file.exists]:
            hook_packages.append(name)
        if hook_files[1].exists:
            link_hook_packages.append(name)
            _, closure = _plugin_dependency_graph(entries, name)
            link_hook_closures[name] = sorted(closure.keys())
    hook_packages_src = ", ".join(["{}: {}".format(repr(name), repr(pubspec_version(entries[name]["pubspec"]))) for name in hook_packages])
    link_hook_packages_src = ", ".join(["{}: {}".format(repr(name), repr(pubspec_version(entries[name]["pubspec"]))) for name in link_hook_packages])
    link_hook_closures_src = ", ".join(["{}: {}".format(repr(name), repr(link_hook_closures[name])) for name in link_hook_packages])
    generated_files = workspace_plugin_files + workspace_path_dep_files
    generated_files_src = "".join(['\n    "{}",'.format(name) for name in generated_files])
    git_cache_srcs = ", ".join(["{}: {}".format(repr(str(label)), repr(package)) for label, package in rctx.attr.git_cache.items()])
    git_setting = '    git = "' + str(Label("//flutter:git")) + '",\n' if rctx.attr.git_cache else ""
    member_paths = ["/".join(_segments(lock_label.package) + _segments(path)) for _, path in workspace_members]
    member_suffixes = [_plugin_target_suffix(path) for path in member_paths]
    member_list = ", ".join([repr(path) for path in member_paths])
    member_debug = ", ".join(['":dart_plugin_registrant_{}.dart"'.format(suffix) for suffix in member_suffixes])
    member_release = ", ".join(['":dart_plugin_registrant_release_{}.dart"'.format(suffix) for suffix in member_suffixes])
    member_path_deps = ", ".join(['":path_deps_{}.json"'.format(suffix) for suffix in member_suffixes])
    rctx.file("BUILD.bazel", """load("{composition_bzl}", "dart_test_deps", "pub_lock_check", "pub_workspace")
load("{hook_packages_bzl}", "flutter_hook_packages")

package(default_visibility = ["//visibility:public"])

pub_workspace(
    name = "workspace",
    member_paths = [{member_paths}],
    member_debug = [{member_debug}],
    member_release = [{member_release}],
    member_path_deps = [{member_path_deps}],
    root_debug = ":dart_plugin_registrant.dart",
    root_release = ":dart_plugin_registrant_release.dart",
    root_path_deps = ":path_deps_root.json",
)

exports_files([
    "package_config.json",
    "project_package_config.json",
    "package_graph.json",
    "plugins_metadata.json",
    "workspace_members.json",
    "dart_plugin_registrant.dart",
    "dart_plugin_registrant_release.dart",{generated_files}{sdk_config}
    "pubspec.lock",
    "path_deps_root.json",
    "lock_project_dir",
    "validation_manifest_exec_paths.json",
])

filegroup(
    name = "lib",
    srcs = [{lib}],
)

pub_lock_check(
    name = "lock_check",
    lock = ":pubspec.lock",
    package_config = ":package_config.json",
    validation_manifests = ":validation_manifests",
    pub_srcs = [":lib"],
    git_cache = {{{git_cache}}},
    root = {root},
    hub = "{hub}",
{git_setting})

flutter_hook_packages(
    name = "all",
    srcs = [{all}],
    package_dirs = {{{package_dirs}}},
    hook_packages = {{{hook_packages}}},
    link_hook_packages = {{{link_hook_packages}}},
    link_hook_closures = {{{link_hook_closures}}},
)

{generator_targets}

filegroup(
    name = "validation_manifests",
    srcs = glob(["validation_manifests/**"]) + ["validation_manifest_exec_paths.json"],
)

# The debug kernel of the hub's direct packages, shared by every flutter_test on
# this hub. See dart_test_deps.
dart_test_deps(
    name = "test_deps",
    hub = "{hub}",
    lock_name = "{lock_name}",
    libraries = [{libraries}],
    packages = [{packages}],
    package_config = "package_config.json",
    pub_srcs = [":lib"],
)
""".format(
        member_paths = member_list,
        member_debug = member_debug,
        member_release = member_release,
        member_path_deps = member_path_deps,
        composition_bzl = rctx.attr.composition_bzl,
        hook_packages_bzl = rctx.attr.hook_packages_bzl,
        package_dirs = package_dirs_src,
        hook_packages = hook_packages_src,
        link_hook_packages = link_hook_packages_src,
        link_hook_closures = link_hook_closures_src,
        generated_files = generated_files_src,
        sdk_config = '\n    "sdk_package_config.json",' if rctx.attr.lock_name == "flutter_tools" else "",
        git_cache = git_cache_srcs,
        root = repr(lock_label.package or "."),
        git_setting = git_setting,
        hub = rctx.attr.name,
        lock_name = rctx.attr.lock_name,
        lib = ", ".join(lib_srcs),
        all = ", ".join(all_srcs),
        generator_targets = generator_targets,
        libraries = ", ".join(['"{}"'.format(uri) for uri in sorted(libraries.keys())]),
        packages = ", ".join(['"{}"'.format(name) for name in sorted(direct)]),
    ))

def _pub_roots_impl(rctx):
    rctx.file("roots.txt", "\n".join(rctx.attr.roots) + ("\n" if rctx.attr.roots else ""))
    rctx.file("BUILD.bazel", 'package(default_visibility = ["//visibility:public"])\nexports_files(["roots.txt"])\n')

_pub_roots = repository_rule(
    implementation = _pub_roots_impl,
    attrs = {"roots": attr.string_list()},
)

def _missing_pub_hub_impl(rctx):
    message = """=== PUB LOCK CHECK FAILED ===
Root: {root}
Lock: {lock}
Flutter SDK: @flutter_sdk (selected by flutter.sdk)
Refresh all locks: bazel run @rules_flutter_core//flutter:pub_get_all
Refresh this root: cd {root} && bazel run @rules_flutter_core//flutter -- pub get""".format(root = rctx.attr.root, lock = rctx.attr.lock_path)
    rctx.file("BUILD.bazel", "fail({})\n".format(repr(message)))

_missing_pub_hub = repository_rule(
    implementation = _missing_pub_hub_impl,
    attrs = {
        "lock_path": attr.string(mandatory = True),
        "root": attr.string(mandatory = True),
    },
)

def _root_package_name(pubspec_text):
    for raw in pubspec_text.split("\n"):
        if raw.startswith("name:"):
            return raw[len("name:"):].strip().strip("\"'")
    fail("pubspec.yaml: no top-level name")

pub_hub = repository_rule(
    implementation = _pub_hub_impl,
    doc = "The package configs, plugin metadata and file groups of one pubspec.lock.",
    attrs = {
        "lock": attr.label(allow_single_file = True, mandatory = True),
        "pubspec": attr.label(allow_single_file = True, mandatory = True),
        "path_package_root": attr.label(allow_single_file = True),
        "hosted": attr.label_keyed_string_dict(allow_files = True),
        "git": attr.label_keyed_string_dict(allow_files = True),
        "git_cache": attr.label_keyed_string_dict(allow_files = True),
        "sdk": attr.string_list(),
        "test_deps_exclude": attr.string_list(
            doc = "Packages left out of the test deps kernel. A test that imports one compiles it itself; see dart_test_deps.",
        ),
        "lock_name": attr.string(mandatory = True, doc = "The hub's name in pub.lock, for messages."),
        "composition_bzl": attr.string(mandatory = True, doc = "The label of composition.bzl, which the generated BUILD file loads dart_test_deps from."),
        "hook_packages_bzl": attr.string(mandatory = True, doc = "Label loaded by generated hub BUILD files for private package metadata."),
    },
)

def _pub_impl(mctx):
    hubs = {}
    roots = []
    for module in mctx.modules:
        if module.is_root:
            for lock in module.tags.lock:
                roots.append(lock.lock.package or ".")
    _pub_roots(name = "flutter_pub_roots", roots = sorted(roots))
    for module in mctx.modules:
        for lock in module.tags.lock:
            if lock.lock.name.rpartition("/")[2] != "pubspec.lock":
                fail("pub.lock: lock label {} must name a file called pubspec.lock; rename the file or update the lock label.".format(lock.lock))
            mctx.watch(lock.lock)

            # Package repositories use `<hub>-<package>` for hosted and git sources.
            # Pub package names cannot contain `-`, so hub names stay unambiguous.
            if "-" in lock.name:
                fail("pub.lock: hub name {} must not contain `-`".format(lock.name))
            if lock.name in hubs:
                fail("pub.lock: hub {} declared twice".format(lock.name))
            hubs[lock.name] = True

            if not mctx.path(lock.lock).exists:
                _missing_pub_hub(
                    name = lock.name,
                    lock_path = str(lock.lock),
                    root = lock.lock.package or ".",
                )
                continue
            resolved = resolve_lock(mctx.read(lock.lock))

            hosted = {}
            git = {}
            git_cache = {}
            for package in resolved["git"]:
                repo = "{}-{}".format(lock.name, package["name"])
                cache_repo = "{}-{}-git-cache".format(lock.name, package["name"])
                _pub_git(
                    name = repo,
                    url = package["url"],
                    commit = package["commit"],
                    path = package["path"],
                    package = package["name"],
                    build_file_content = _PACKAGE_BUILD,
                )
                _pub_git_cache(
                    name = cache_repo,
                    url = package["url"],
                    commit = package["commit"],
                    package = package["name"],
                    build_file_content = _GIT_CACHE_BUILD,
                )
                git["@{}//:pubspec.yaml".format(repo)] = package["name"]
                git_cache["@{}//:git_cache".format(cache_repo)] = package["name"]
            for package in resolved["hosted"]:
                repo = "{}-{}".format(lock.name, package["name"])
                _pub_archive(
                    name = repo,
                    urls = ["{server}/api/archives/{name}-{version}.tar.gz".format(
                        server = package["url"],
                        name = package["name"],
                        version = package["version"],
                    )],
                    sha256 = package["sha256"],
                    build_file_content = _PACKAGE_BUILD,
                )
                hosted["@{}//:pubspec.yaml".format(repo)] = package["name"]

            pub_hub(
                name = lock.name,
                lock = lock.lock,
                pubspec = lock.lock.same_package_label(lock.lock.name.rpartition("/")[0] + "/pubspec.yaml" if "/" in lock.lock.name else "pubspec.yaml"),
                hosted = hosted,
                path_package_root = lock.path_package_root,
                git = git,
                git_cache = git_cache,
                sdk = [package["name"] for package in resolved["sdk"]],
                test_deps_exclude = lock.test_deps_exclude,
                lock_name = lock.name,
                composition_bzl = str(Label("//flutter:composition.bzl")),
                hook_packages_bzl = str(Label("//flutter/private:hook_packages.bzl")),
            )

    return mctx.extension_metadata(reproducible = True)

_lock_tag = tag_class(
    doc = "One pubspec.lock and the hub repository generated from it.",
    attrs = {
        "name": attr.string(mandatory = True, doc = "Hub repository name, e.g. `pub`. Unique across every module using this extension."),
        "lock": attr.label(
            mandatory = True,
            allow_single_file = True,
            doc = "The project's pubspec.lock. pubspec.yaml must sit beside it.",
        ),
        "path_package_root": attr.label(
            allow_single_file = True,
            doc = "File label whose directory resolves relative path packages in the lock, instead of the directory containing the lock.",
        ),
        "test_deps_exclude": attr.string_list(
            doc = "Packages to leave out of the test deps kernel, by name. A direct package whose libraries do not compile there fails the build naming it; list it here, and each test that imports it compiles it itself.",
        ),
    },
)

pub = module_extension(
    implementation = _pub_impl,
    doc = "Creates one pub hub repository per `lock` tag, from that tag's pubspec.lock. Hub names must be unique across every module that uses this extension.",
    tag_classes = {"lock": _lock_tag},
)
