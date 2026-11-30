"""Validate a staged pub lock with the Flutter SDK's offline Pub resolver."""

import argparse
import difflib
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlparse


def hosted_cache_dir(url):
    parsed = urlparse(url)
    if parsed.hostname in ["localhost", "127.0.0.1", "::1"]:
        url = "localhost" + (":" + str(parsed.port) if parsed.port else "") + parsed.path
    elif url.startswith("https://"):
        url = url[len("https://"):]
    return re.sub(r'[<>:"\\/|?*%]', lambda match: "%{}".format(ord(match.group(0))), url)


def lock_packages(lock_text, source):
    blocks = re.findall(r"^  (\w+):\n(.*?)(?=^  \w+:\n|^sdks:)", lock_text, re.M | re.S)
    packages = {}
    for name, block in blocks:
        if "source: " + source not in block:
            continue
        if source == "hosted":
            version = re.search(r'^    version: "([^"]+)"', block, re.M)
            digest = re.search(r'^      sha256: "?([0-9a-f]{64})"?$', block, re.M)
            url = re.search(r'^      url: "([^"]+)"', block, re.M)
            if version and digest and url:
                packages[name] = (version.group(1), digest.group(1), hosted_cache_dir(url.group(1)))
        elif source == "git":
            url = re.search(r'^      url: "([^"]+)"', block, re.M)
            commit = re.search(r"^      resolved-ref: ([0-9a-f]{40})$", block, re.M)
            if url and commit:
                packages[name] = (url.group(1), commit.group(1))
    return packages


def path_dependencies(pubspec_text):
    dependencies = []
    section = None
    package_indent = -1
    package = None
    for raw in pubspec_text.splitlines():
        line = raw.rstrip()
        stripped = line.lstrip(" ")
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(stripped)
        if indent == 0:
            section = stripped[:-1] if stripped.endswith(":") else None
            package_indent = -1
            package = None
        elif section in {"dependencies", "dev_dependencies", "dependency_overrides"}:
            if package_indent == -1 and stripped.endswith(":"):
                package_indent = indent
                package = stripped[:-1].strip("\"'")
            elif indent <= package_indent:
                package_indent = indent if stripped.endswith(":") else -1
                package = stripped[:-1].strip("\"'") if package_indent != -1 else None
            elif package and stripped.startswith("path:"):
                path = stripped[len("path:"):].split("#", 1)[0].strip().strip("\"'")
                if path:
                    dependencies.append((package, path))
    return dependencies


def git_cache_name(url):
    name = urlparse(url).path.rsplit("/", 1)[-1]
    if name.endswith(".git"):
        name = name[:-4]
    return re.sub(r"[^a-zA-Z0-9._-]", "_", name)[:50] + "-" + hashlib.sha1(url.encode()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dart", required=True, type=Path)
    parser.add_argument("--sdk-version", required=True, type=Path)
    parser.add_argument("--git", type=Path)
    parser.add_argument("--git-cache", action="append", nargs=2, default=[])
    parser.add_argument("--pubspec", required=True, type=Path)
    parser.add_argument("--lock", required=True, type=Path)
    parser.add_argument("--package-config", required=True, type=Path)
    parser.add_argument("--manifest-paths", required=True, type=Path)
    parser.add_argument("--manifest", action="append", default=[])
    parser.add_argument("--flutter-root", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--root", required=True)
    parser.add_argument("--hub", required=True)
    args = parser.parse_args()
    sdk_data = args.sdk_version.read_text().strip()
    try:
        sdk_data = json.loads(sdk_data)
        sdk_version = sdk_data.get("frameworkVersion", sdk_data.get("version", "unknown"))
    except json.JSONDecodeError:
        sdk_version = sdk_data
    dart = args.dart.resolve()
    flutter_root = args.flutter_root.resolve()
    config = json.loads(args.package_config.read_text())
    roots = {p["name"]: (args.package_config.parent / p["rootUri"]).resolve() for p in config["packages"]}
    manifest_paths = json.loads(args.manifest_paths.read_text())
    root_manifest = next((p for p in args.manifest if p.endswith("validation_manifests/pubspec.yaml")), None)
    if root_manifest is None or root_manifest not in manifest_paths:
        raise SystemExit("PUB LOCK CHECK FAILED\nRoot: {}\nLock: {}\nFlutter SDK: {}\nroot pubspec is absent from declared staged manifests\nRefresh all locks: bazel run @rules_flutter_core//flutter:pub_get_all".format(args.root, args.lock, sdk_version))
    root_manifest_path = Path(manifest_paths[root_manifest])
    if root_manifest_path.is_absolute() or ".." in root_manifest_path.parts:
        raise SystemExit("PUB LOCK CHECK FAILED\nRoot: {}\nLock: {}\nFlutter SDK: {}\nroot pubspec path escapes the staged execroot: {}\nRefresh all locks: bazel run @rules_flutter_core//flutter:pub_get_all".format(args.root, args.lock, sdk_version, root_manifest_path))
    project_dir_path = root_manifest_path.parent
    with tempfile.TemporaryDirectory(prefix="pub-lock-check-") as temp:
        root = Path(temp)
        for manifest in args.manifest:
            if manifest not in manifest_paths:
                raise SystemExit("PUB LOCK CHECK FAILED\nRoot: {}\nLock: {}\nFlutter SDK: {}\nmanifest has no declared execroot path: {}\nRefresh all locks: bazel run @rules_flutter_core//flutter:pub_get_all".format(args.root, args.lock, sdk_version, manifest))
            relative = Path(manifest_paths[manifest])
            if relative.is_absolute() or ".." in relative.parts:
                raise SystemExit("PUB LOCK CHECK FAILED\nRoot: {}\nLock: {}\nFlutter SDK: {}\nmanifest path escapes the staged execroot: {}\nRefresh all locks: bazel run @rules_flutter_core//flutter:pub_get_all".format(args.root, args.lock, sdk_version, relative))
            destination = root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(manifest, destination)
        project = root / project_dir_path
        lock = project / "pubspec.lock"
        lock.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(args.lock, lock)
        original = lock.read_bytes()
        checked_manifests = {root / Path(path) for path in manifest_paths.values()}
        for staged_manifest in checked_manifests:
            if not staged_manifest.is_file():
                continue
            for package, dependency_path in path_dependencies(staged_manifest.read_text()):
                candidate = Path(dependency_path)
                resolved = (staged_manifest.parent / candidate).resolve()
                try:
                    resolved.relative_to(root.resolve())
                except ValueError:
                    raise SystemExit("""PUB LOCK CHECK FAILED
Root: {root}
Lock: {lock}
Flutter SDK: {sdk}
Path dependency {package} at {path} resolves outside the staged execroot.
Refresh all locks: bazel run @rules_flutter_core//flutter:pub_get_all
Refresh this root: cd {root} && bazel run @rules_flutter_core//flutter -- pub get""".format(root=args.root, lock=args.lock, sdk=sdk_version, package=package, path=dependency_path))
        cache = root / "pub-cache"
        home = root / "home"
        home.mkdir()
        private_bin = root / "bin"
        search_path = "/usr/bin:/bin:/usr/sbin:/sbin"
        if args.git:
            private_bin.mkdir()
            (private_bin / "git").symlink_to(args.git.resolve())
            search_path = str(private_bin) + ":" + search_path
        env = {
            "HOME": str(home),
            "PUB_CACHE": str(cache),
            "FLUTTER_ROOT": str(flutter_root),
            "PATH": search_path,
            "GIT_CONFIG_NOSYSTEM": "1",
        }
        lock_text = original.decode()
        for name, (version, digest, host) in lock_packages(lock_text, "hosted").items():
            if name not in roots:
                raise SystemExit("locked hosted package {} has no package-config entry".format(name))
            package_cache = cache / "hosted" / host / (name + "-" + version)
            package_cache.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(roots[name], package_cache, symlinks=True)
            hashes = cache / "hosted-hashes" / host
            hashes.mkdir(parents=True, exist_ok=True)
            (hashes / (name + "-" + version + ".sha256")).write_text(digest)
        git_cache_roots = {}
        for name, cached_file in args.git_cache:
            cached_path = Path(cached_file)
            cache_dirs = [parent for parent in cached_path.parents if parent.name == ".pub_git_cache"]
            if not cache_dirs:
                raise SystemExit("locked Git package {} has a malformed staged Git cache".format(name))
            git_cache_roots[name] = cache_dirs[0].parent
        for name, (url, commit) in lock_packages(lock_text, "git").items():
            if name not in roots:
                raise SystemExit("locked Git package {} has no package-config entry".format(name))
            if name not in git_cache_roots:
                raise SystemExit("locked Git package {} has no staged Pub Git cache".format(name))
            if not args.git:
                raise SystemExit("""PUB LOCK CHECK FAILED
Root: {root}
Lock: {lock}
Flutter SDK: {sdk}
host Git is required to validate this lock's Git sources
Refresh all locks: bazel run @rules_flutter_core//flutter:pub_get_all
Refresh this root: cd {root} && bazel run @rules_flutter_core//flutter -- pub get""".format(root=args.root, lock=args.lock, sdk=sdk_version))
            bare_source = git_cache_roots[name] / ".pub_git_cache"
            if not bare_source.is_dir():
                raise SystemExit("locked Git package {} has no staged Pub Git cache".format(name))
            cache_name = git_cache_name(url)
            bare_cache = cache / "git" / "cache" / cache_name
            checkout_cache = cache / "git" / (cache_name.rsplit("-", 1)[0] + "-" + commit)
            bare_cache.parent.mkdir(parents=True, exist_ok=True)
            checkout_cache.parent.mkdir(parents=True, exist_ok=True)
            if bare_cache.exists():
                command = ["git", "--git-dir=" + str(bare_cache), "fetch", "--no-tags", str(bare_source), commit]
                result = subprocess.run(command, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                if result.returncode:
                    raise SystemExit("""PUB LOCK CHECK FAILED
Root: {root}
Lock: {lock}
Flutter SDK: {sdk}
{output}
Refresh all locks: bazel run @rules_flutter_core//flutter:pub_get_all
Refresh this root: cd {root} && bazel run @rules_flutter_core//flutter -- pub get""".format(root=args.root, lock=args.lock, sdk=sdk_version, output=result.stdout))
            else:
                shutil.copytree(bare_source, bare_cache)
                for directory in ("refs/heads", "refs/tags", "objects/info", "objects/pack"):
                    (bare_cache / directory).mkdir(parents=True, exist_ok=True)
            if not checkout_cache.exists():
                command = ["git", "clone", "--no-hardlinks", str(bare_cache), str(checkout_cache)]
                result = subprocess.run(command, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                if result.returncode:
                    raise SystemExit("""PUB LOCK CHECK FAILED
Root: {root}
Lock: {lock}
Flutter SDK: {sdk}
{output}
Refresh all locks: bazel run @rules_flutter_core//flutter:pub_get_all
Refresh this root: cd {root} && bazel run @rules_flutter_core//flutter -- pub get""".format(root=args.root, lock=args.lock, sdk=sdk_version, output=result.stdout))
            command = ["git", "-C", str(checkout_cache), "checkout", "--detach", commit]
            result = subprocess.run(command, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            if result.returncode:
                raise SystemExit("""PUB LOCK CHECK FAILED
Root: {root}
Lock: {lock}
Flutter SDK: {sdk}
{output}
Refresh all locks: bazel run @rules_flutter_core//flutter:pub_get_all
Refresh this root: cd {root} && bazel run @rules_flutter_core//flutter -- pub get""".format(root=args.root, lock=args.lock, sdk=sdk_version, output=result.stdout))
        cmd = [str(dart), "pub", "get", "--offline", "--no-precompile"]
        result = subprocess.run(cmd, cwd=project, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if result.returncode:
            message = result.stdout
            if "could not find package" in message.lower() or "not found in cache" in message.lower():
                message += "\nOffline cache miss indicates the lock is stale or a locked package is unavailable."
            raise SystemExit("""PUB LOCK CHECK FAILED
Root: {root}
Lock: {lock}
Flutter SDK: {sdk}
{output}
Refresh all locks: bazel run @rules_flutter_core//flutter:pub_get_all
Refresh this root: cd {root} && bazel run @rules_flutter_core//flutter -- pub get""".format(root=args.root, lock=args.lock, sdk=sdk_version, output=message))
        regenerated = lock.read_bytes()
        if regenerated != original:
            diff = "".join(difflib.unified_diff(original.decode(errors="replace").splitlines(True), regenerated.decode(errors="replace").splitlines(True), fromfile="locked", tofile="pub get"))
            raise SystemExit("""PUB LOCK CHECK FAILED
Root: {root}
Lock: {lock}
Flutter SDK: {sdk}
{diff}
Refresh all locks: bazel run @rules_flutter_core//flutter:pub_get_all
Refresh this root: cd {root} && bazel run @rules_flutter_core//flutter -- pub get""".format(root=args.root, lock=args.lock, sdk=sdk_version, diff=diff))
        args.out.write_text("lock unchanged\n")


if __name__ == "__main__":
    main()
