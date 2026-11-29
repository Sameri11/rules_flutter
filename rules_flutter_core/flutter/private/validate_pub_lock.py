"""Run offline pub against a staged copy of one package and its locked cache."""

import argparse
import difflib
import json
import hashlib
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlparse


def hosted_cache_dir(url):
    parsed = urlparse(url)
    if parsed.hostname in ["localhost", "127.0.0.1", "::1"]:
        url = "localhost" + (":{}".format(parsed.port) if parsed.port else "") + parsed.path
    elif url.startswith("https://"):
        url = url[len("https://"):]
    return re.sub(r'[<>:"\\/|?*%]', lambda match: "%{}".format(ord(match.group(0))), url)

def locked_hosted(lock_text):
    blocks = re.findall(r"^  (\w+):\n(.*?)(?=^  \w+:\n|^sdks:)", lock_text, re.M | re.S)
    packages = {}
    for name, block in blocks:
        if "source: hosted" not in block:
            continue
        version = re.search(r'^    version: "([^"]+)"', block, re.M)
        digest = re.search(r'^      sha256: "?([0-9a-f]{64})"?$', block, re.M)
        url = re.search(r'^      url: "([^"]+)"', block, re.M)
        if version and digest and url:
            packages[name] = (version.group(1), digest.group(1), hosted_cache_dir(url.group(1)), url.group(1))
    return packages

def locked_git(lock_text):
    blocks = re.findall(r"^  (\w+):\n(.*?)(?=^  \w+:\n|^sdks:)", lock_text, re.M | re.S)
    packages = {}
    for package, block in blocks:
        if "source: git" not in block:
            continue
        url = re.search(r'^      url: "([^"]+)"', block, re.M)
        commit = re.search(r"^      resolved-ref: ([0-9a-f]{40})$", block, re.M)
        if url and commit:
            packages[package] = (url.group(1), commit.group(1))
    return packages

def git_cache_name(url):
    name = urlparse(url).path.rsplit("/", 1)[-1]
    if name.endswith(".git"):
        name = name[:-4]
    name = re.sub(r"[^a-zA-Z0-9._-]", "_", name)[:50]
    return name + "-" + hashlib.sha1(url.encode()).hexdigest()




def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dart", required=True, type=Path)
    parser.add_argument("--pubspec", required=True, type=Path)
    parser.add_argument("--lock", required=True, type=Path)
    parser.add_argument("--package-config", required=True, type=Path)
    parser.add_argument("--project-dir", required=True)
    parser.add_argument("--flutter-root", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--source", action="append", default=[], metavar="EXEC_PATH=RELATIVE_PATH")
    args = parser.parse_args()

    dart = args.dart.resolve()
    flutter_root = args.flutter_root.resolve()
    original_lock = args.lock.read_bytes()
    config = json.loads(args.package_config.read_text())
    roots = {p["name"]: (args.package_config.parent / p["rootUri"]).resolve() for p in config["packages"]}
    with tempfile.TemporaryDirectory(prefix="pub-lock-check-") as temp:
        scratch = Path(temp) / "workspace"
        project = scratch / args.project_dir
        project.mkdir(parents=True)
        shutil.copy2(args.pubspec, project / "pubspec.yaml")
        (project / "pubspec.lock").write_bytes(original_lock)

        for source in args.source:
            source_path, relative_path = source.split("=", 1)
            destination = project / relative_path
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_path, destination)

        cache = Path(temp) / "pub-cache"
        lock_text = original_lock.decode()
        for name, (version, digest, host, _url) in locked_hosted(lock_text).items():
            package_root = roots.get(name)
            if package_root is None:
                raise SystemExit("locked package {} has no package-config entry".format(name))
            package_cache = cache / "hosted" / host / (name + "-" + version)
            package_cache.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(package_root, package_cache, symlinks=True)
            hash_dir = cache / "hosted-hashes" / host
            hash_dir.mkdir(parents=True, exist_ok=True)
            (hash_dir / (name + "-" + version + ".sha256")).write_text(digest)

        for name, (url, commit) in locked_git(lock_text).items():
            package_root = roots.get(name)
            if package_root is None:
                raise SystemExit("locked Git package {} has no package-config entry".format(name))
            cache_name = git_cache_name(url)
            bare_source = package_root / ".pub_git_cache"
            checkout_source = package_root / ".pub_git_checkout"
            if not bare_source.is_dir() or not checkout_source.is_dir():
                raise SystemExit("locked Git package {} has no staged pub Git cache".format(name))
            bare_cache = cache / "git" / "cache" / cache_name
            checkout_cache = cache / "git" / (cache_name.rsplit("-", 1)[0] + "-" + commit)
            bare_cache.parent.mkdir(parents=True, exist_ok=True)
            checkout_cache.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(bare_source, bare_cache, symlinks=True)
            shutil.copytree(checkout_source, checkout_cache, symlinks=True)

        home = Path(temp) / "home"
        home.mkdir()
        env = {
            "HOME": str(home),
            "PUB_CACHE": str(cache),
            "FLUTTER_ROOT": str(flutter_root),
        }
        result = subprocess.run(
            [str(dart), "pub", "get", "--offline", "--no-precompile"],
            cwd=project,
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        if result.returncode:
            private_hosts = sorted({host for _, _, host, _ in locked_hosted(lock_text).values() if host != "pub.dev"})
            if private_hosts:
                layout = ["staged hosted cache:"]
                for host in private_hosts:
                    for category in ("hosted", "hosted-hashes"):
                        root = cache / category / host
                        layout.append(str(root.relative_to(cache)) + ("/" if root.is_dir() else " [missing]"))
                        if root.is_dir():
                            layout.extend(
                                str(path.relative_to(cache))
                                for path in sorted(root.rglob("*"))
                            )
                raise SystemExit(result.stdout + "\n" + "\n".join(layout))
            raise SystemExit(result.stdout)
        regenerated = (project / "pubspec.lock").read_bytes()
        if regenerated != original_lock:
            before = original_lock.decode(errors="replace").splitlines(True)
            after = regenerated.decode(errors="replace").splitlines(True)
            diff = "".join(difflib.unified_diff(before, after, fromfile="locked", tofile="pub get"))
            raise SystemExit("pub lock differs after offline pub get:\n" + diff)
        args.out.write_text("lock unchanged\n")


if __name__ == "__main__":
    main()
