#!/usr/bin/env python3
"""Prepare deterministic release bytes and quickstart files from git objects."""
import argparse
import hashlib
import io
import os
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODULES = ("rules_flutter_core", "rules_flutter_android")
OVERRIDES = ("sameri11_rules_flutter_core", "sameri11_rules_flutter_android")
QUICKSTART = (".bazelversion", ".bazelrc", "MODULE.bazel", "BUILD.bazel", "android/app/BUILD.bazel", "test/widget_test.dart")
MODES = {"100644": 0o644, "100755": 0o755}


def git(*args, cwd=ROOT, data=None):
    return subprocess.run(["git", "-C", str(cwd), *args], input=data, check=True, stdout=subprocess.PIPE).stdout


def valid(version, sha):
    if not re.fullmatch(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", version):
        raise ValueError("version must be vX.Y.Z")
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("sha must be 40 lowercase hex characters")


def tree_files(rev, paths, cwd=ROOT):
    rows = []
    for line in git("ls-tree", "-r", "-z", "--full-tree", rev, "--", *paths, cwd=cwd).split(b"\x00"):
        if line:
            meta, rawpath = line.split(b"\t", 1)
            mode, _, oid = meta.decode().split()
            if mode not in MODES:
                raise ValueError("unsupported git mode " + mode)
            rows.append((rawpath.decode(), MODES[mode], oid))
    stream = io.BytesIO(git("cat-file", "--batch", cwd=cwd, data=b"".join((oid + "\n").encode() for _, _, oid in rows)))
    result = []
    for path, mode, _ in rows:
        size = int(stream.readline().split()[2])
        result.append((path, mode, stream.read(size)))
        stream.read(1)
    return result


def archive(files, prefix):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for path, mode, data in files:
            info = tarfile.TarInfo(prefix + "/" + path)
            info.mode, info.size = mode, len(data)
            tar.addfile(info, io.BytesIO(data))
    return out.getvalue()


def changelog_section(text, version):
    lines, heading = text.splitlines(), "## " + version
    try:
        start = lines.index(heading)
    except ValueError:
        raise ValueError("missing changelog section " + heading)
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    if not "\n".join(lines[start + 1:end]).strip():
        raise ValueError("empty changelog section " + heading)
    return "\n".join(lines[start:end]).strip()


def rewrite_module(text, version, digest, prefix):
    url = "https://github.com/Sameri11/rules_flutter/releases/download/{0}/rules_flutter-{0}.tar".format(version)
    for module, directory in zip(OVERRIDES, MODULES):
        pattern = r"archive_override\(\s*module_name = \"" + re.escape(module) + r"\",.*?\n\)"
        match = re.search(pattern, text, re.S)
        if not match:
            raise ValueError("missing archive_override for " + module)
        replacement = ('archive_override(\n    module_name = "{0}",\n    sha256 = "{1}",\n    strip_prefix = "{2}/{3}",\n    type = "tar",\n    urls = ["{4}"],\n)'.format(module, digest, prefix, directory, url))
        text = text[:match.start()] + replacement + text[match.end():]
    for dep in OVERRIDES:
        text, count = re.subn(r'(bazel_dep\(name = "' + dep + r'", version = ")[^"]+(")', r'\g<1>' + version[1:] + r'\2', text)
        if count != 1:
            raise ValueError("missing bazel_dep for " + dep)
    return text


def prepare(version, sha, output):
    valid(version, sha)
    prefix = "rules_flutter-" + version
    files = tree_files(sha, ("LICENSE",) + MODULES)
    if {p.split("/")[0] for p, _, _ in files} != {"LICENSE", *MODULES}:
        raise ValueError("commit is missing release paths")
    data = archive(files, prefix)
    digest = hashlib.sha256(data).hexdigest()
    output.mkdir(parents=True, exist_ok=True)
    name = "rules_flutter-" + version + ".tar"
    (output / name).write_bytes(data)
    starter = tree_files(sha, ("tests/archive_consumer",))
    by_path = {p.removeprefix("tests/archive_consumer/"): (mode, content) for p, mode, content in starter}
    for path in QUICKSTART:
        if path not in by_path:
            raise ValueError("commit lacks quickstart file " + path)
        target = output / "quickstart" / path
        target.parent.mkdir(parents=True, exist_ok=True)
        mode, content = by_path[path]
        if path == "MODULE.bazel":
            content = rewrite_module(content.decode(), version, digest, prefix).encode()
        target.write_bytes(content)
        target.chmod(mode)
    changelog = tree_files(sha, ("CHANGELOG.md",))
    if len(changelog) != 1:
        raise ValueError("commit lacks CHANGELOG.md")
    section = changelog_section(changelog[0][2].decode(), version)
    deps = "\n".join('bazel_dep(name = "sameri11_rules_flutter_{0}", version = "{1}")'.format(m, version[1:]) for m in ("core", "android"))
    snippet = deps + "\n\n" + "\n\n".join(
        ('```starlark\narchive_override(\n    module_name = "sameri11_rules_flutter_{0}",\n    urls = ["https://github.com/Sameri11/rules_flutter/releases/download/{1}/{2}"],\n    sha256 = "{3}",\n    type = "tar",\n    strip_prefix = "{4}/rules_flutter_{0}",\n)\n```'.format(m, version, name, digest, prefix)) for m in ("core", "android"))
    (output / "release-notes.md").write_text(section + "\n\n" + snippet + "\n\nThe README at this tag still shows the previous version.\n")
    print(digest)


def verify(path, expected):
    if not re.fullmatch(r"[0-9a-f]{64}", expected) or hashlib.sha256(Path(path).read_bytes()).hexdigest() != expected:
        raise ValueError("sha256 mismatch or malformed expected digest")


def selftest():
    files = [("x", 0o644, b"payload")]
    first = archive(files, "rules_flutter-v1.2.3")
    for mask in (0o022, 0o077):
        old = __import__("os").umask(mask)
        try:
            assert archive(files, "rules_flutter-v1.2.3") == first
        finally:
            __import__("os").umask(old)
    for version in ("v1.2", "v01.2.3", "1.2.3"):
        try:
            valid(version, "a" * 40)
            raise AssertionError("accepted invalid version " + version)
        except ValueError:
            pass
    for sha in ("a" * 39, "A" * 40, "g" * 40):
        try:
            valid("v1.2.3", sha)
            raise AssertionError("accepted invalid sha")
        except ValueError:
            pass
    with tempfile.TemporaryDirectory() as temp:
        subprocess.run(["git", "init", "-q", temp], check=True)
        git("config", "user.name", "Selftest", cwd=temp)
        git("config", "user.email", "selftest@example.invalid", cwd=temp)
        root = Path(temp)
        (root / "LICENSE").write_bytes(b"license")
        for module in MODULES:
            (root / module).mkdir()
            (root / module / "MODULE.bazel").write_bytes(module.encode())
        git("add", ".", cwd=temp)
        git("commit", "-qm", "first", cwd=temp)
        first = git("rev-parse", "HEAD", cwd=temp).decode().strip()
        os.utime(root / "LICENSE", (1, 1))
        git("commit", "--allow-empty", "-qm", "same tree", cwd=temp)
        second = git("rev-parse", "HEAD", cwd=temp).decode().strip()
        one = archive(tree_files(first, ("LICENSE",) + MODULES, cwd=temp), "rules_flutter-v1.2.3")
        two = archive(tree_files(second, ("LICENSE",) + MODULES, cwd=temp), "rules_flutter-v1.2.3")
        assert one == two
    assert changelog_section("## Unreleased\nbody\n\n## v1.2.3\nnotes\n", "v1.2.3") == "## v1.2.3\nnotes"
    for changelog in ("## Unreleased\nbody\n", "## Unreleased\nbody\n\n## v1.2.3\n\n"):
        try:
            changelog_section(changelog, "v1.2.3")
        except ValueError:
            pass
        else:
            raise AssertionError("accepted missing or empty release section")
    print("release preparation selftest passed")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("selftest")
    build = sub.add_parser("prepare")
    build.add_argument("version")
    build.add_argument("sha")
    build.add_argument("output", type=Path)
    check = sub.add_parser("verify")
    check.add_argument("file", type=Path)
    check.add_argument("sha256")
    args = parser.parse_args()
    try:
        if args.command == "selftest":
            selftest()
        elif args.command == "prepare":
            prepare(args.version, args.sha, args.output)
        else:
            verify(args.file, args.sha256)
    except (ValueError, subprocess.CalledProcessError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
