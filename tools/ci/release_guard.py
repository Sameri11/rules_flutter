#!/usr/bin/env python3
"""Validate the archive-consumer pin and changelog section structure."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODULES = ("sameri11_rules_flutter_core", "sameri11_rules_flutter_android")
SHA = "a1c47d7e7d383b68439ac8fc89281ab538d36a9b"
OLD_HASH = "f4b64132538065294c5afab1a3194f91c33bbad9f06464dad55ac4db70337b3d"
OLD_PREFIX = "Sameri11-rules_flutter-a1c47d7"


def blocks(text):
    matches = list(re.finditer(r"archive_override\(\s*module_name = \"([^\"]+)\",(.*?)\n\)", text, re.S))
    return {m.group(1): m.group(2) for m in matches}


def check_pin(text):
    found = blocks(text)
    if set(found) != set(MODULES):
        raise ValueError("expected exactly the two archive overrides")
    values = {}
    for module, body in found.items():
        def value(key):
            match = re.search(r"\b" + key + r" = \"([^\"]*)\"", body)
            if not match:
                raise ValueError("missing " + key + " in " + module)
            return match.group(1)
        urls = re.search(r"urls = \[\"([^\"]+)\"\]", body)
        if not urls:
            raise ValueError("missing url in " + module)
        values[module] = (urls.group(1), value("sha256"), value("strip_prefix"), value("type"))
    pair = list(values.values())
    if pair[0] == ("https://api.github.com/repos/Sameri11/rules_flutter/tarball/" + SHA, OLD_HASH, OLD_PREFIX + "/rules_flutter_core", "tar.gz") and pair[1] == (pair[0][0], OLD_HASH, OLD_PREFIX + "/rules_flutter_android", "tar.gz"):
        if 'bazel_dep(name = "sameri11_rules_flutter_core", version = "0.1.0"' not in text or 'bazel_dep(name = "sameri11_rules_flutter_android", version = "0.1.0"' not in text:
            raise ValueError("bootstrap dependency versions mismatch")
        return "commit"
    core, android = pair
    for module, item in zip(MODULES, pair):
        url, digest, prefix, kind = item
        match = re.fullmatch(r"https://github\.com/Sameri11/rules_flutter/releases/download/(v\d+\.\d+\.\d+)/rules_flutter-\1\.tar", url)
        if not match or not re.fullmatch(r"[0-9a-f]{64}", digest) or kind != "tar" or prefix != "rules_flutter-" + match.group(1) + "/" + ("rules_flutter_core" if module.endswith("core") else "rules_flutter_android"):
            raise ValueError("invalid release override for " + module)
        version = match.group(1)[1:]
        if 'bazel_dep(name = "' + module + '", version = "' + version + '"' not in text:
            raise ValueError("bazel_dep version mismatch for " + module)
    if core[0] != android[0] or core[1] != android[1] or core[2].split("/")[0] != android[2].split("/")[0]:
        raise ValueError("release override values disagree")
    return "release"


def check_release_list(text, version):
    try:
        releases = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError("release API returned invalid JSON") from exc
    if not isinstance(releases, list) or any(not isinstance(item, dict) for item in releases):
        raise ValueError("release API response is not a release list")
    found = [item for item in releases if item.get("tag_name") == version]
    if found:
        ids = ", ".join(str(item.get("id", "unknown")) for item in found)
        raise ValueError("release or draft already exists: " + ids)


def check_changelog(text):
    lines = text.splitlines()
    heads = [i for i, line in enumerate(lines) if line.startswith("## ")]
    if not heads or lines[heads[0]] != "## Unreleased":
        raise ValueError("## Unreleased must be first")
    seen = set()
    for n, start in enumerate(heads):
        title = lines[start]
        if title in seen:
            raise ValueError("duplicate changelog heading " + title)
        seen.add(title)
        if title != "## Unreleased" and not re.fullmatch(r"## v(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)", title):
            raise ValueError("invalid changelog heading " + title)
        end = heads[n + 1] if n + 1 < len(heads) else len(lines)
        if not "\n".join(lines[start + 1:end]).strip():
            raise ValueError("empty changelog section " + title)


def selftest():
    fixture = (ROOT / "tests/archive_consumer/MODULE.bazel").read_text()
    assert check_pin(fixture) == "commit"
    for old, bad in ((OLD_HASH, "0" * 64), (OLD_PREFIX, "wrong"), ("tar.gz", "zip"), (SHA, "0" * 40)):
        check = fixture.replace(old, bad)
        try:
            check_pin(check)
        except ValueError:
            pass
        else:
            raise AssertionError("accepted mismatch " + old)
    try:
        check_pin(fixture.replace("archive_override(", "archive_removed(", 1))
    except ValueError:
        pass
    else:
        raise AssertionError("accepted one override")
    release = fixture
    release = release.replace("https://api.github.com/repos/Sameri11/rules_flutter/tarball/" + SHA, "https://github.com/Sameri11/rules_flutter/releases/download/v0.2.0/rules_flutter-v0.2.0.tar")
    release = release.replace(OLD_HASH, "a" * 64).replace(OLD_PREFIX, "rules_flutter-v0.2.0")
    release = release.replace('type = "tar.gz"', 'type = "tar"').replace('version = "0.1.0"', 'version = "0.2.0"')
    assert check_pin(release) == "release"
    for old, bad in (
        ("https://github.com/Sameri11/rules_flutter/releases/download/v0.2.0/rules_flutter-v0.2.0.tar", "https://invalid.example/file"),
        ("a" * 64, "b" * 64),
        ("v0.2.0", "v0.3.0"),
        ("rules_flutter-v0.2.0", "wrong-prefix"),
        ('type = "tar"', 'type = "tar.gz"'),
        ('version = "0.2.0"', 'version = "0.3.0"'),
    ):
        try:
            check_pin(release.replace(old, bad, 1))
        except ValueError:
            pass
        else:
            raise AssertionError("accepted release mismatch " + old)
    for response in ('[{"id": 7, "tag_name": "v1.2.3", "draft": true}]', "not json", '{"message":"API failure"}'):
        try:
            check_release_list(response, "v1.2.3")
        except ValueError:
            pass
        else:
            raise AssertionError("accepted an existing draft or API error")
    change = "## Unreleased\nNotes\n\n## v1.2.3\nRelease notes\n"
    check_changelog(change)
    for broken in ("## v1.2.3\nNotes\n", "## Unreleased\n\n## v1.2.3\nNotes\n", "## Unreleased\nNotes\n\n## v1.2.3\n\n", "## Unreleased\nNotes\n\n## v1.2.3\nRelease\n\n## v1.2.3\nDuplicate\n"):
        try:
            check_changelog(broken)
        except ValueError:
            pass
        else:
            raise AssertionError("accepted invalid changelog")
    print("release guard selftest passed")


def main():
    if len(sys.argv) == 4 and sys.argv[1] == "--release-list":
        check_release_list(Path(sys.argv[2]).read_text(), sys.argv[3])
        return
    if sys.argv[1:] == ["--selftest"]:
        selftest()
        return
    check_pin((ROOT / "tests/archive_consumer/MODULE.bazel").read_text())
    check_changelog((ROOT / "CHANGELOG.md").read_text())


if __name__ == "__main__":
    main()
