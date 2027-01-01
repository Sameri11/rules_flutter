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
from unittest.mock import patch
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


def tracked_markdown(root):
    names = subprocess.check_output(
        ["git", "-C", str(root), "ls-files", "-z", "--", "docs", "README.md"]
    ).decode().split("\0")
    result = []
    for name in filter(None, names):
        path = root / name
        if path.is_symlink() or not path.is_file():
            continue
        if path.suffix == ".md":
            result.append((name, path))
    return result


def repository_parts(source, target):
    parsed = urlparse(target)
    if parsed.scheme or parsed.netloc or not parsed.path or parsed.path.startswith("/"):
        return None
    parts = []
    for part in (PurePosixPath(source).parent / unquote(parsed.path)).parts:
        if part == "..":
            if not parts:
                raise CheckError(f"repository link escapes checkout: {source} -> {target}")
            parts.pop()
        elif part != ".":
            parts.append(part)
    return parts


def rewrite_link(target, source, root):
    parts = repository_parts(source, target)
    if parts is None:
        return target
    parsed = urlparse(target)
    suffix = ("#" + parsed.fragment) if parsed.fragment else ""
    if source == "README.md" and parts and parts[0] == "docs":
        candidate = root.joinpath(*parts)
        if not candidate.is_file() and not candidate.is_dir():
            raise CheckError(f"repository link target is missing: {source} -> {target}")
        return "/".join(parts[1:]) + suffix
    if parts and parts[0] == "docs":
        return target
    if parts == ["README.md"]:
        depth = len(PurePosixPath(source).parent.parts) - 1
        return "../" * depth + "index.md" + suffix
    candidate = root.joinpath(*parts)
    if not candidate.is_file() and not candidate.is_dir():
        raise CheckError(f"repository link target is missing: {source} -> {target}")
    kind = "tree" if candidate.is_dir() else "blob"
    return REPO + kind + "/main/" + "/".join(parts) + suffix


def stage(root=ROOT, website=WEBSITE):
    source = website / "site-src"
    shutil.rmtree(source, ignore_errors=True)
    source.mkdir(parents=True)
    pages = tracked_markdown(root)
    if not pages:
        raise CheckError("no tracked Markdown pages")
    for name, path in pages:
        if name == "README.md":
            destination = source / "index.md"
        else:
            destination = source / Path(name).relative_to("docs")
        destination.parent.mkdir(parents=True, exist_ok=True)
        text = path.read_text(encoding="utf-8")
        text = LINK.sub(
            lambda match: match[1] + rewrite_link(match[2], name, root) + match[3],
            text,
        )
        destination.write_text(text, encoding="utf-8")
    (source / "stylesheets").mkdir(exist_ok=True)
    shutil.copyfile(website / "extra.css", source / "stylesheets" / "extra.css")
    return {path.relative_to(source).as_posix() for path in source.rglob("*.md")}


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
    relative = path[len("/rules_flutter/"):]
    if not relative or relative.endswith("/"):
        relative += "index.html"
    candidate = site / relative
    if candidate.is_dir():
        candidate /= "index.html"
    return candidate


def check(site, staged, navigation=None):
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
        pages[file] = parser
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
        matches = pages.get(output_page(site, joined))
        if matches is None:
            errors.append(f"missing page: {source_url} -> {href}")
        elif parsed.fragment and unquote(parsed.fragment) not in matches.ids:
            errors.append(f"missing anchor: {source_url} -> {href}")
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


def zensical_path(venv):
    executable = Path(venv) / "bin" / "zensical"
    if executable.is_file():
        return executable
    executable = shutil.which("zensical")
    if executable:
        return Path(executable)
    raise CheckError("zensical is not installed; activate the website venv")


def tip_outcome(sha, tip):
    if not tip:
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
        root = Path(temp)
        output = root / "output"
        assert write_tip_result("a", lambda: "a", output) == 0
        assert output.read_text() == "deploy=true\n"
        output.write_text("")
        assert write_tip_result("a", lambda: "b", output) == 0
        assert output.read_text() == "deploy=false\n"
        for error in (OSError("lookup"), subprocess.CalledProcessError(1, ["gh"])):
            assert write_tip_result("a", lambda: (_ for _ in ()).throw(error), output) == 1
        assert write_tip_result("a", lambda: "", output) == 1

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        (root / "docs").mkdir()
        (root / "docs/install.md").write_text("# Install")
        (root / "LICENSE").write_text("license")
        (root / ".bazelrc").write_text("")
        (root / "examples").mkdir()
        assert rewrite_link("docs/install.md#heading", "README.md", root) == "install.md#heading"
        assert rewrite_link("../.bazelrc", "docs/install.md", root) == REPO + "blob/main/.bazelrc"
        assert rewrite_link("../examples", "docs/install.md", root) == REPO + "tree/main/examples"
        for target, source, message in (
            ("missing-site-file.txt", "README.md", "repository link target is missing"),
            ("docs/nope.md", "README.md", "repository link target is missing"),
            ("../../LICENSE", "docs/install.md", "repository link escapes checkout"),
        ):
            try:
                rewrite_link(target, source, root)
            except CheckError as error:
                if message not in str(error):
                    raise AssertionError(f"expected {message!r}, got {error!r}")
            else:
                raise AssertionError(f"{message} was not reported")
        fake = root / "venv/bin/zensical"
        fake.parent.mkdir(parents=True)
        fake.touch()
        assert zensical_path(root / "venv") == fake
        with patch(__name__ + ".shutil.which", return_value=str(fake)):
            assert zensical_path(root) == fake
        with patch(__name__ + ".shutil.which", return_value=None):
            try:
                zensical_path(root / "missing-venv")
            except CheckError:
                pass
            else:
                raise AssertionError("missing Zensical executable was accepted")
        (root / "website").mkdir()
        (root / "website/extra.css").write_text("")
        with patch(__name__ + ".tracked_markdown", return_value=[]):
            try:
                stage(root, root / "website")
            except CheckError:
                pass
            else:
                raise AssertionError("no tracked pages were accepted")

    navigation = {"index.md", "api/README.md"}

    def fixture(site, home_href="#top"):
        (site / "api").mkdir(exist_ok=True)
        (site / "index.html").write_text(f'<a id="top"></a><a href="{home_href}">home</a>')
        (site / "api/index.html").write_text('<a id="good"></a><a href="#">self</a>')

    def rejected(site, expected, nav=navigation, home_href="#top"):
        fixture(site, home_href)
        try:
            check(site, navigation, nav)
        except CheckError as error:
            if expected not in str(error):
                raise AssertionError(f"expected {expected!r}, got {error!r}")
            return
        raise AssertionError(f"planted {expected} defect was accepted")

    with tempfile.TemporaryDirectory() as temp:
        site = Path(temp) / "site"
        site.mkdir()
        fixture(site)
        check(site, navigation, navigation)
        rejected(site, "missing anchor", home_href="api/#broken")
        rejected(site, "missing page", home_href="nope/")
        rejected(site, "site-prefix escape", home_href="/api/")
        rejected(site, "missing page", home_href="https://sameri11.github.io/rules_flutter/nope/")
        rejected(site, "site-prefix escape", home_href="https://sameri11.github.io/outside/")
        (site / "api/index.html").unlink()
        try:
            check(site, navigation, navigation)
        except CheckError as error:
            assert "missing published pages" in str(error)
        else:
            raise AssertionError("missing published page was accepted")
        fixture(site)
        try:
            check(site, navigation, {"index.md"})
        except CheckError as error:
            assert "navigation mismatch" in str(error)
        else:
            raise AssertionError("page missing from navigation was accepted")
        fixture(site)
        try:
            check(site, navigation, navigation | {"missing.md"})
        except CheckError as error:
            assert "missing pages ['missing.md']" in str(error)
        else:
            raise AssertionError("navigation entry without a page was accepted")
        fixture(site)
        (site / "rogue.txt").write_text("unexpected")
        try:
            check(site, navigation, navigation)
        except CheckError as error:
            assert "unexpected published file" in str(error)
        else:
            raise AssertionError("stray published file was accepted")
        (site / "rogue.txt").unlink()
        (site / "index.html").write_text("<main>no links</main>")
        (site / "api/index.html").write_text("<main>no links</main>")
        try:
            check(site, navigation, navigation)
        except CheckError as error:
            assert "no pages or links" in str(error)
        else:
            raise AssertionError("site without links was accepted")
        shutil.rmtree(site)
        site.mkdir()
        try:
            check(site, navigation, navigation)
        except CheckError as error:
            assert "no pages or links" in str(error)
        else:
            raise AssertionError("site without pages was accepted")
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
                check=True, text=True, stdout=subprocess.PIPE,
            ).stdout.strip(),
            os.environ["GITHUB_OUTPUT"],
        )
    try:
        staged = stage()
        zensical = zensical_path(os.environ.get("VIRTUAL_ENV", ""))
        subprocess.run([str(zensical), "build", "--clean", "--strict"], cwd=WEBSITE, check=True)
        check(SITE, staged)
    except (CheckError, subprocess.CalledProcessError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
