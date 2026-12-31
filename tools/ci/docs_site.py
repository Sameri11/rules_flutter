#!/usr/bin/env python3
"""Build and validate the published documentation site."""

from __future__ import annotations

import argparse
import html.parser
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from urllib.parse import unquote, urljoin, urlparse

ROOT = Path(__file__).resolve().parents[2]
WEBSITE = ROOT / "website"
SOURCE = WEBSITE / "site-src"
SITE = WEBSITE / "site"
PREFIX = "https://sameri11.github.io/rules_flutter/"
REPO = "https://github.com/Sameri11/rules_flutter/"
LINK = re.compile(r"(!?\[[^]]*\]\()([^\s)]+)([^)]*\))")


class CheckError(Exception):
    pass


def tracked_markdown():
    names = subprocess.check_output(
        ["git", "-C", str(ROOT), "ls-files", "-z", "--", "docs", "README.md"],
        text=False,
    ).decode().split("\0")
    result = []
    for name in filter(None, names):
        path = ROOT / name
        if path.is_symlink() or not path.is_file():
            continue
        if path.suffix == ".md":
            result.append((name, path))
    return result


def rewrite_link(target, source, root=ROOT):
    parsed = urlparse(target)
    if parsed.scheme or parsed.netloc or target.startswith("#"):
        return target
    path = unquote(parsed.path)
    if path.startswith("/"):
        return target
    base = PurePosixPath(source).parent
    parts = []
    for part in (base / path).parts:
        if part == "..":
            if parts:
                parts.pop()
        elif part not in (".", ""):
            parts.append(part)
    if parts and parts[0] == "docs":
        return target
    suffix = ("#" + parsed.fragment) if parsed.fragment else ""
    if parts == ["README.md"]:
        depth = len(base.parts) - 1
        return "../" * depth + "index.md" + suffix
    kind = "tree" if root.joinpath(*parts).is_dir() else "blob"
    destination = REPO + kind + "/main/" + "/".join(parts)
    return destination + suffix


def stage():
    shutil.rmtree(SOURCE, ignore_errors=True)
    SOURCE.mkdir(parents=True)
    pages = tracked_markdown()
    if not pages:
        raise CheckError("no tracked Markdown pages")
    tracked = {name for name, _ in pages}
    for name, path in pages:
        if name == "README.md":
            destination = SOURCE / "index.md"
        else:
            destination = SOURCE / Path(name).relative_to("docs")
        destination.parent.mkdir(parents=True, exist_ok=True)
        text = path.read_text(encoding="utf-8")
        def replace(match):
            target = match[2]
            if name == "README.md":
                target = readme_link(target, ROOT)
                if target != match[2]:
                    return match[1] + target + match[3]
            else:
                check_repository_target(ROOT, name, target)
            return match[1] + rewrite_link(target, name) + match[3]
        text = LINK.sub(replace, text)
        destination.write_text(text, encoding="utf-8")
    css = WEBSITE / "extra.css"
    if css.is_file():
        (SOURCE / "stylesheets").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(css, SOURCE / "stylesheets" / "extra.css")
    return {path.relative_to(SOURCE).as_posix() for path in SOURCE.rglob("*.md")}


class PageParser(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids = set()
        self.links = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        if tag == "a" and "href" in attrs:
            self.links.append(attrs["href"])


def output_page(site, url):
    parsed = urlparse(url)
    path = unquote(parsed.path)
    if not path.startswith("/rules_flutter/"):
        raise CheckError("link escapes the /rules_flutter/ site prefix: " + url)
    relative = path[len("/rules_flutter/"):]
    if not relative or relative.endswith("/"):
        relative += "index.html"
    candidate = site / relative
    if candidate.is_dir():
        candidate /= "index.html"
    return candidate


def check(site, staged, navigation=None, source=SOURCE):
    html_files = sorted(site.rglob("*.html"))
    expected_html = {
        ("index.html" if page == "index.md" else
         str(PurePosixPath(page).parent / "index.html") if PurePosixPath(page).name == "README.md" else
         str(PurePosixPath(page).with_suffix("")) + "/index.html")
        for page in staged
    }
    pages = {}
    links = []
    for file in html_files:
        if file.name == "404.html":
            continue
        parser = PageParser()
        parser.feed(file.read_text(encoding="utf-8"))
        relative = file.relative_to(site).as_posix()
        url_path = relative[:-10] if relative.endswith("index.html") else relative
        url = PREFIX + url_path
        if relative.endswith("index.html") and url_path:
            url = PREFIX + url_path
        pages[url] = parser
        links.extend((url, href) for href in parser.links)
    if not pages or not links:
        raise CheckError("site has no pages or links")
    if navigation is None:
        with (WEBSITE / "zensical.toml").open("rb") as config:
            nav = tomllib.load(config)["project"]["nav"]
        navigation = set()
        def collect(items):
            for item in items:
                if isinstance(item, dict):
                    for value in item.values():
                        if isinstance(value, str):
                            navigation.add(value)
                        else:
                            collect(value)
        collect(nav)
    nav_pages = set(navigation)
    staged_pages = set(staged)
    if nav_pages != staged_pages:
        missing = sorted(nav_pages - staged_pages)
        unlisted = sorted(staged_pages - nav_pages)
        raise CheckError(f"navigation mismatch: missing pages {missing}; unlisted pages {unlisted}")
    errors = []
    for source_url, href in links:
        joined = urljoin(source_url, href)
        parsed = urlparse(joined)
        if parsed.netloc != "sameri11.github.io" or not parsed.path.startswith("/rules_flutter/"):
            if parsed.scheme in ("http", "https") and parsed.netloc == "sameri11.github.io":
                errors.append(f"site-prefix escape: {source_url} -> {href}")
            continue
        target = output_page(site, joined)
        target_url = target.as_uri()
        matches = next((parser for url, parser in pages.items() if output_page(site, url) == target), None)
        if matches is None:
            errors.append(f"missing page: {source_url} -> {href}")
        elif parsed.fragment and unquote(parsed.fragment) not in matches.ids:
            errors.append(f"missing anchor: {source_url} -> {href}")
    for page in staged:
        if not (source / page).is_file():
            errors.append("missing staged page: " + page)
    actual_html = {file.relative_to(site).as_posix() for file in html_files}
    if expected_html - actual_html:
        errors.append("missing published pages: " + ", ".join(sorted(expected_html - actual_html)))
    generated = {"404.html", "sitemap.xml", "robots.txt", "search.json", "stylesheets/extra.css"}
    for file in site.rglob("*"):
        if not file.is_file():
            continue
        rel = file.relative_to(site).as_posix()
        if rel in generated or rel.startswith("assets/"):
            continue
        if rel in expected_html:
            continue
        errors.append("unexpected published file: " + rel)
    if errors:
        raise CheckError("\n".join(errors))
    print(f"Checked {len(pages)} pages and {len(links)} links")


def readme_link(target, root):
    parsed = urlparse(target)
    if parsed.path.startswith("docs/"):
        if not (root / unquote(parsed.path)).is_file():
            raise CheckError(f"repository link target is missing: README.md -> {target}")
        return target[len("docs/"):]
    check_repository_target(root, "README.md", target)
    return target


def check_repository_target(root, source, target):
    parsed = urlparse(target)
    if parsed.scheme or parsed.netloc or target.startswith("#") or not parsed.path:
        return
    path = unquote(parsed.path)
    if path.startswith("/"):
        return
    parts = []
    for part in (PurePosixPath(source).parent / path).parts:
        if part == "..":
            if parts:
                parts.pop()
        elif part not in (".", ""):
            parts.append(part)
    if parts and parts[0] != "docs":
        candidate = root.joinpath(*parts)
        if not candidate.is_file() and not candidate.is_dir():
            raise CheckError(f"repository link target is missing: {source} -> {target}")


def tip_outcome(sha, tip, failed=False):
    if failed or not tip:
        return "fail"
    return "deploy" if sha == tip else "skip"


def write_tip_result(sha, lookup, output_path):
    try:
        tip = lookup()
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"main tip lookup failed: {error}", file=sys.stderr)
        return 1
    outcome = tip_outcome(sha, tip)
    if outcome == "fail":
        print("main tip lookup returned an empty SHA", file=sys.stderr)
        return 1
    deploy = outcome == "deploy"
    with open(output_path, "a", encoding="utf-8") as output:
        output.write(f"deploy={str(deploy).lower()}\n")
    print(f"{'Deploying current main tip' if deploy else 'Skipping stale deployment'}: run {sha}, main {tip}")
    return 0


def selftest():
    assert tip_outcome("a", "a") == "deploy"
    assert tip_outcome("a", "b") == "skip"
    assert tip_outcome("a", "") == "fail"
    with tempfile.TemporaryDirectory() as temp:
        output = Path(temp) / "output"
        assert write_tip_result("a", lambda: "a", output) == 0
        assert output.read_text() == "deploy=true\n"
        output.write_text("")
        assert write_tip_result("a", lambda: "b", output) == 0
        assert output.read_text() == "deploy=false\n"
        assert write_tip_result("a", lambda: (_ for _ in ()).throw(OSError("lookup")), output) == 1
        assert write_tip_result("a", lambda: "", output) == 1
    assert readme_link("docs/install.md", ROOT) == "install.md"
    assert readme_link("docs/install.md#android-quickstart", ROOT) == "install.md#android-quickstart"
    assert readme_link("tests/archive_consumer/", ROOT) == "tests/archive_consumer/"
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        (root / ".bazelrc").write_text("")
        (root / "examples").mkdir()
        assert rewrite_link("../.bazelrc", "docs/install.md", root) == REPO + "blob/main/.bazelrc"
        assert rewrite_link("../examples", "docs/install.md", root) == REPO + "tree/main/examples"
    try:
        readme_link("missing-site-file.txt", ROOT)
    except CheckError:
        pass
    else:
        raise AssertionError("README missing page link was accepted")
    try:
        readme_link("missing-site-file.txt", ROOT)
    except CheckError:
        pass
    else:
        raise AssertionError("missing repository file was accepted")
    assert "install.md" == "docs/install.md"[len("docs/"):]
    navigation = {"index.md", "api/README.md"}
    def fixture(site, home_href="#top"):
        (site / "api").mkdir(exist_ok=True)
        (site / "index.html").write_text(f'<a id="top"></a><a href="{home_href}">home</a>')
        (site / "api/index.html").write_text('<a id="good"></a><a href="#">self</a>')
    def rejected(site, source, expected, nav=navigation, home_href="#top"):
        fixture(site, home_href)
        try:
            check(site, navigation, nav, source)
        except CheckError as error:
            if expected not in str(error):
                raise AssertionError(f"expected {expected!r}, got {error!r}")
            return
        raise AssertionError(f"planted {expected} defect was accepted")
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        site, source = root / "site", root / "source"
        site.mkdir()
        (source / "api").mkdir(parents=True)
        (source / "index.md").write_text("home")
        (source / "api/README.md").write_text("API")
        fixture(site)
        check(site, navigation, navigation, source)
        rejected(site, source, "missing anchor", home_href="api/#broken")
        rejected(site, source, "site-prefix escape", home_href="/api/")
        (site / "api/index.html").unlink()
        try:
            check(site, navigation, navigation, source)
        except CheckError as error:
            assert "missing published pages" in str(error)
        else:
            raise AssertionError("missing published page was accepted")
        fixture(site)
        try:
            check(site, navigation, {"index.md"}, source)
        except CheckError as error:
            assert "navigation mismatch" in str(error)
        else:
            raise AssertionError("page missing from navigation was accepted")
        fixture(site)
        try:
            check(site, navigation, navigation | {"missing.md"}, source)
        except CheckError as error:
            assert "missing pages ['missing.md']" in str(error)
        else:
            raise AssertionError("navigation entry without a page was accepted")
        fixture(site)
        (site / "rogue.txt").write_text("unexpected")
        try:
            check(site, navigation, navigation, source)
        except CheckError as error:
            assert "unexpected published file" in str(error)
        else:
            raise AssertionError("stray published file was accepted")
        (site / "rogue.txt").unlink()
        (site / "index.html").write_text("<main>no links</main>")
        (site / "api/index.html").write_text("<main>no links</main>")
        try:
            check(site, navigation, navigation, source)
        except CheckError as error:
            assert "no pages or links" in str(error)
        else:
            raise AssertionError("site without links was accepted")
    try:
        readme_link("missing-site-file.txt", ROOT)
    except CheckError:
        pass
    else:
        raise AssertionError("README missing-file link was accepted")
    print("docs site selftest passed")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--check-tip", action="store_true")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    if args.check_tip:
        sha = os.environ.get("GITHUB_SHA", "")
        return write_tip_result(
            sha,
            lambda: subprocess.run(
                ["gh", "api", "repos/Sameri11/rules_flutter/commits/main", "--jq", ".sha"],
                check=True, text=True, capture_output=True,
            ).stdout.strip(),
            os.environ["GITHUB_OUTPUT"],
        )
    try:
        staged = stage()
        env = os.environ.copy()
        executable = Path(env.get("VIRTUAL_ENV", "")) / "bin" / "zensical"
        zensical = str(executable) if executable.is_file() else shutil.which("zensical")
        if not zensical:
            raise CheckError("zensical is not installed; activate the website venv")
        subprocess.run([zensical, "build", "--clean", "--strict"], cwd=WEBSITE, check=True)
        check(SITE, staged)
    except (CheckError, subprocess.CalledProcessError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
