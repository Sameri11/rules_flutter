#!/usr/bin/env python3
"""Validate the archive-consumer pin, changelog and release preconditions."""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/release"))
import prepare

MODULES = ("sameri11_rules_flutter_core", "sameri11_rules_flutter_android")
SHA = "a1c47d7e7d383b68439ac8fc89281ab538d36a9b"
OLD_HASH = "f4b64132538065294c5afab1a3194f91c33bbad9f06464dad55ac4db70337b3d"
OLD_PREFIX = "Sameri11-rules_flutter-a1c47d7"
BOOTSTRAP_MODULE = '''module(name = "archive_consumer", version = "0.0.1")
bazel_dep(name = "sameri11_rules_flutter_core", version = "0.1.0", repo_name = "rules_flutter_core")
bazel_dep(name = "sameri11_rules_flutter_android", version = "0.1.0", repo_name = "rules_flutter_android")
archive_override(
    module_name = "sameri11_rules_flutter_core",
    sha256 = "f4b64132538065294c5afab1a3194f91c33bbad9f06464dad55ac4db70337b3d",
    strip_prefix = "Sameri11-rules_flutter-a1c47d7/rules_flutter_core",
    type = "tar.gz",
    urls = ["https://api.github.com/repos/Sameri11/rules_flutter/tarball/a1c47d7e7d383b68439ac8fc89281ab538d36a9b"],
)
archive_override(
    module_name = "sameri11_rules_flutter_android",
    sha256 = "f4b64132538065294c5afab1a3194f91c33bbad9f06464dad55ac4db70337b3d",
    strip_prefix = "Sameri11-rules_flutter-a1c47d7/rules_flutter_android",
    type = "tar.gz",
    urls = ["https://api.github.com/repos/Sameri11/rules_flutter/tarball/a1c47d7e7d383b68439ac8fc89281ab538d36a9b"],
)
'''


def blocks(text):
    matches = list(re.finditer(r"archive_override\(\s*module_name = \"([^\"]+)\",(.*?)\n\)", text, re.S))
    if len(matches) != len(MODULES):
        raise ValueError("expected exactly two archive overrides")
    return {m.group(1): m.group(2) for m in matches}


def check_pin(text):
    found = blocks(text)
    if set(found) != set(MODULES):
        raise ValueError("expected exactly the two archive overrides")

    def dependency_version(module, expected=None):
        repo_name = "rules_flutter_core" if module.endswith("core") else "rules_flutter_android"
        pattern = r'^bazel_dep\(name = "' + re.escape(module) + r'", version = "([^"]+)", repo_name = "' + repo_name + r'"\)$'
        matches = re.findall(pattern, text, re.M)
        if len(matches) != 1 or expected is not None and matches[0] != expected:
            raise ValueError("bazel_dep version or repo_name mismatch for " + module)
        return matches[0]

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
        for module in MODULES:
            dependency_version(module, "0.1.0")
        return "commit"
    core, android = pair
    for module, item in zip(MODULES, pair):
        url, digest, prefix, kind = item
        version = dependency_version(module)
        if not re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", version):
            raise ValueError("invalid release version for " + module)
        release_version = "v" + version
        expected_url = "https://github.com/Sameri11/rules_flutter/releases/download/{0}/rules_flutter-{0}.tar".format(release_version)
        if url != expected_url:
            raise ValueError("invalid release URL for " + module)
        directory = "rules_flutter_core" if module.endswith("core") else "rules_flutter_android"
        expected_prefix = "rules_flutter-" + version + "/" + directory
        if not re.fullmatch(r"[0-9a-f]{64}", digest) or kind != "tar" or prefix != expected_prefix:
            raise ValueError("invalid release override for " + module)
    if core[0] != android[0] or core[1] != android[1] or core[2].split("/")[0] != android[2].split("/")[0]:
        raise ValueError("release override values disagree")
    return "release"


def _json(text, label):
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(label + " returned invalid JSON") from exc


def check_main_comparison(text, sha):
    result = _json(text, "main comparison")
    if not isinstance(result, dict) or result.get("status") not in ("ahead", "identical"):
        raise ValueError("candidate SHA is not reachable from main: " + sha)


def check_ci_runs(text, sha):
    result = _json(text, "CI runs API")
    runs = result.get("workflow_runs") if isinstance(result, dict) else None
    if not isinstance(runs, list):
        raise ValueError("CI runs API response has no workflow_runs list")
    candidates = [r for r in runs if isinstance(r, dict) and r.get("head_sha") == sha and r.get("event") == "push" and r.get("head_branch") == "main"]
    if not candidates:
        raise ValueError("no main push CI run for " + sha)
    latest = max(candidates, key=lambda r: (r.get("run_number", 0), r.get("run_attempt", 0)))
    if latest.get("status") != "completed" or latest.get("conclusion") != "success":
        raise ValueError("latest main push CI run is not successful")


def check_tag_status(status, version):
    if status == "404":
        return
    if status == "200":
        raise ValueError("tag already exists: " + version)
    raise ValueError("tag API query failed with status " + status)


def check_release_list(text, version):
    releases = _json(text, "release API")
    if not isinstance(releases, list) or any(not isinstance(item, dict) for item in releases):
        raise ValueError("release API response is not a release list")
    found = [item for item in releases if item.get("tag_name") == version]
    if found:
        ids = ", ".join(str(item.get("id", "unknown")) for item in found)
        raise ValueError("release or draft already exists: " + ids)


def check_equal(left, right, label):
    if Path(left).read_bytes() != Path(right).read_bytes():
        raise ValueError(label + " differ")


def check_digest(path, expected):
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("invalid expected archive digest")
    actual = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    if actual != expected:
        raise ValueError("archive digest mismatch")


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
    fixture = BOOTSTRAP_MODULE
    assert check_pin(fixture) == "commit"
    for old, bad in ((OLD_HASH, "0" * 64), (OLD_PREFIX, "wrong"), ("tar.gz", "zip"), (SHA, "0" * 40)):
        try:
            check_pin(fixture.replace(old, bad, 1))
        except ValueError:
            pass
        else:
            raise AssertionError("accepted commit mismatch " + old)
    try:
        check_pin(fixture.replace("archive_override(", "archive_removed(", 1))
    except ValueError:
        pass
    else:
        raise AssertionError("accepted one override")
    changed_bootstrap_dep = fixture.replace(
        'bazel_dep(name = "sameri11_rules_flutter_core", version = "0.1.0"',
        'bazel_dep(name = "sameri11_rules_flutter_core", version = "0.2.0"',
        1,
    )
    try:
        check_pin(changed_bootstrap_dep)
    except ValueError:
        pass
    else:
        raise AssertionError("accepted a changed bootstrap dependency version")

    version, digest = "v1.2.3", "a" * 64
    prefix = "rules_flutter-1.2.3"
    release = prepare.rewrite_module(fixture, version, digest, prefix)
    assert check_pin(release) == "release"
    for bad in (
        release.replace(version, "v1.2.4", 1),
        release.replace(digest, "b" * 64, 1),
        release.replace(prefix, "wrong-prefix", 1),
        release.replace(prefix, "rules_flutter-v1.2.3"),
        release.replace(digest, "A" * 64),
        release.replace("/releases/download/", "/archive/"),
        release.replace('type = "tar"', 'type = "tar.gz"', 1),
        release.replace('version = "1.2.3"', 'version = "1.2.4"', 1),
        release.replace('version = "1.2.3"', 'version = "01.2.3"').replace("v1.2.3", "v01.2.3").replace("rules_flutter-1.2.3", "rules_flutter-01.2.3"),
        release.replace("archive_override(", "archive_removed(", 1),
    ):
        try:
            check_pin(bad)
        except ValueError:
            pass
        else:
            raise AssertionError("accepted release pin mismatch")

    check_changelog("## Unreleased\nNotes\n\n## v1.2.3\nRelease notes\n")
    for broken in (
        "## Unreleased\nNotes\n\n## 1.2.3\nRelease\n",
        "## v1.2.3\nNotes\n",
        "## Unreleased\n\n## v1.2.3\nNotes\n",
        "## Unreleased\nNotes\n\n## v1.2.3\n\n",
        "## Unreleased\nNotes\n\n## v1.2.3\nRelease\n\n## v1.2.3\nDuplicate\n",
    ):
        try:
            check_changelog(broken)
        except ValueError:
            pass
        else:
            raise AssertionError("accepted invalid changelog")

    check_tag_status("404", "v1.2.3")
    for status in ("200", "403", "error"):
        try:
            check_tag_status(status, "v1.2.3")
        except ValueError:
            pass
        else:
            raise AssertionError("accepted tag/API state " + status)
    check_release_list("[]", "v1.2.3")
    for release_item in (
        {"id": 7, "tag_name": "v1.2.3", "draft": True},
        {"id": 8, "tag_name": "v1.2.3", "draft": False},
        {"id": 9, "tag_name": "v1.2.3", "draft": False, "prerelease": True},
    ):
        try:
            check_release_list(json.dumps([release_item]), "v1.2.3")
        except ValueError:
            pass
        else:
            raise AssertionError("accepted an existing release " + str(release_item))
    for response in ("not json", '{"message":"API failure"}'):
        try:
            check_release_list(response, "v1.2.3")
        except ValueError:
            pass
        else:
            raise AssertionError("accepted release API error")

    check_main_comparison('{"status":"ahead"}', "a" * 40)
    check_main_comparison('{"status":"identical"}', "a" * 40)
    for comparison in ('{"status":"behind"}', '{"status":"diverged"}', '{"message":"API error"}', "not json"):
        try:
            check_main_comparison(comparison, "a" * 40)
        except ValueError:
            pass
        else:
            raise AssertionError("accepted invalid main comparison")

    successful = {"head_sha": SHA, "event": "push", "head_branch": "main", "status": "completed", "conclusion": "success", "run_number": 4, "run_attempt": 2}
    check_ci_runs(json.dumps({"workflow_runs": [successful]}), SHA)
    for status, conclusion, event, extra in (
        ("completed", "failure", "push", {}),
        ("completed", "cancelled", "push", {}),
        ("in_progress", None, "push", {}),
        ("completed", "success", "workflow_dispatch", {}),
        ("completed", "success", "workflow_dispatch", {"inputs": {"update-lockfiles": "true"}}),
    ):
        run = dict(successful, status=status, conclusion=conclusion, event=event, **extra)
        try:
            check_ci_runs(json.dumps({"workflow_runs": [run]}), SHA)
        except ValueError:
            pass
        else:
            raise AssertionError("accepted invalid CI run")
    old_failed_attempt = dict(successful, run_number=4, run_attempt=1, conclusion="failure")
    successful_rerun = dict(successful, run_number=4, run_attempt=2)
    check_ci_runs(json.dumps({"workflow_runs": [old_failed_attempt, successful_rerun]}), SHA)
    older_success = dict(successful, run_number=3, run_attempt=1)
    latest_failed = dict(successful, run_number=4, run_attempt=2, conclusion="failure")
    try:
        check_ci_runs(json.dumps({"workflow_runs": [older_success, latest_failed]}), SHA)
    except ValueError:
        pass
    else:
        raise AssertionError("accepted a stale successful CI run")
    for response in ('{"workflow_runs":[]}', "not json", '{"message":"API failure"}'):
        try:
            check_ci_runs(response, SHA)
        except ValueError:
            pass
        else:
            raise AssertionError("accepted empty/error CI API response")

    with __import__("tempfile").TemporaryDirectory() as temp:
        left, right = Path(temp) / "left", Path(temp) / "right"
        left.write_bytes(b"same")
        right.write_bytes(b"same")
        check_equal(left, right, "archive")
        check_digest(left, hashlib.sha256(b"same").hexdigest())
        try:
            check_digest(left, "0" * 64)
        except ValueError:
            pass
        else:
            raise AssertionError("accepted differing archive digest")
        right.write_bytes(b"different")
        try:
            check_equal(left, right, "lock")
        except ValueError:
            pass
        else:
            raise AssertionError("accepted differing artifacts")
    print("release guard selftest passed")


def main():
    if sys.argv[1:] == ["--selftest"]:
        selftest()
        return
    if len(sys.argv) == 4 and sys.argv[1] == "--release-list":
        check_release_list(Path(sys.argv[2]).read_text(), sys.argv[3])
        return
    if len(sys.argv) == 4 and sys.argv[1] == "--check-main":
        check_main_comparison(Path(sys.argv[2]).read_text(), sys.argv[3])
        return
    if len(sys.argv) == 4 and sys.argv[1] == "--check-ci-runs":
        check_ci_runs(Path(sys.argv[2]).read_text(), sys.argv[3])
        return
    if len(sys.argv) == 4 and sys.argv[1] == "--tag-status":
        check_tag_status(sys.argv[2], sys.argv[3])
        return
    if len(sys.argv) == 5 and sys.argv[1] == "--check-equal":
        check_equal(sys.argv[2], sys.argv[3], sys.argv[4])
        return
    if len(sys.argv) == 4 and sys.argv[1] == "--check-sha":
        check_digest(sys.argv[2], sys.argv[3])
        return
    if sys.argv[1:]:
        raise SystemExit("usage: release_guard.py [--selftest|--release-list FILE VERSION|--check-main FILE SHA|--check-ci-runs FILE SHA|--tag-status STATUS VERSION|--check-equal LEFT RIGHT LABEL|--check-sha FILE SHA256]")
    check_pin((ROOT / "tests/archive_consumer/MODULE.bazel").read_text())
    check_changelog((ROOT / "CHANGELOG.md").read_text())


if __name__ == "__main__":
    main()
