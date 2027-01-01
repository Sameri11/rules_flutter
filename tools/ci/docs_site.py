#!/usr/bin/env python3
"""Build and validate the published documentation site."""

from __future__ import annotations

import argparse
import html.parser
import json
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


def page_entries(website):
    with (website / "pages.toml").open("rb") as config:
        entries = tomllib.load(config)
    return entries


def validate_entries(entries, staged):
    staged = set(staged)
    names = set(entries)
    if names - staged:
        raise CheckError("page metadata entries without pages: " + ", ".join(sorted(names - staged)))
    if staged - names:
        raise CheckError("pages without metadata entries: " + ", ".join(sorted(staged - names)))
    for field in ("title", "description"):
        seen = set()
        for page, entry in entries.items():
            value = entry.get(field, "") if isinstance(entry, dict) else ""
            if not isinstance(value, str) or not value.strip():
                raise CheckError(f"empty {field} for {page}")
            normalized = value.strip().casefold()
            if normalized in seen:
                raise CheckError(f"duplicate {field}: {value}")
            seen.add(normalized)


def stage(root=ROOT, website=WEBSITE):
    source = website / "site-src"
    shutil.rmtree(source, ignore_errors=True)
    source.mkdir(parents=True)
    pages = tracked_markdown(root)
    if not pages:
        raise CheckError("no tracked Markdown pages")
    destinations = []
    for name, path in pages:
        if name == "README.md":
            destination = source / "index.md"
        else:
            destination = source / Path(name).relative_to("docs")
        destinations.append((name, path, destination))
    staged = {destination.relative_to(source).as_posix() for _, _, destination in destinations}
    entries = page_entries(website)
    validate_entries(entries, staged)
    for name, path, destination in destinations:
        destination.parent.mkdir(parents=True, exist_ok=True)
        text = path.read_text(encoding="utf-8")
        text = LINK.sub(
            lambda match: match[1] + rewrite_link(match[2], name, root) + match[3],
            text,
        )
        metadata = entries[destination.relative_to(source).as_posix()]
        frontmatter = "---\n" + "".join(
            f"{field}: {json.dumps(metadata[field], ensure_ascii=False)}\n"
            for field in ("title", "description")
        ) + "---\n\n"
        destination.write_text(frontmatter + text, encoding="utf-8")
    (source / "stylesheets").mkdir(exist_ok=True)
    shutil.copyfile(website / "extra.css", source / "stylesheets" / "extra.css")
    shutil.copyfile(website / "social-card.png", source / "social-card.png")
    return staged, entries


class PageParser(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids = set()
        self.links = []
        self.meta = {}
        self.duplicates = set()
        self.title = ""
        self.in_head = False
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "head":
            self.in_head = True
        if "id" in attrs:
            self.ids.add(attrs["id"])
        if tag == "a" and "href" in attrs:
            self.links.append(attrs["href"])
        if tag == "meta":
            key = attrs.get("property", attrs.get("name"))
            if key:
                if key in self.meta and (key == "description" or key.startswith("og:")):
                    self.duplicates.add(key)
                self.meta.setdefault(key, attrs.get("content", ""))
        if tag == "title" and self.in_head:
            self.in_title = True

    def handle_endtag(self, tag):
        if tag == "title" and self.in_title:
            self.in_title = False
        elif tag == "head":
            self.in_head = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data


def page_output(page):
    path = PurePosixPath(page)
    if page == "index.md":
        return "index.html"
    if path.name == "README.md":
        return (path.parent / "index.html").as_posix()
    return path.with_suffix("").as_posix() + "/index.html"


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


def check(site, staged, entries, navigation=None):
    html_files = sorted(site.rglob("*.html"))
    expected_html = {page_output(page) for page in staged}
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
    for page in staged:
        entry = entries[page]
        parser = pages.get(site / page_output(page))
        if parser is None:
            continue
        for key in sorted(parser.duplicates):
            errors.append(f"duplicate meta key {key} for {page}")
        checks = (
            ("title", parser.title, entry["title"] + " - rules_flutter"),
            ("description", parser.meta.get("description", ""), entry["description"]),
            ("og:title", parser.meta.get("og:title", ""), entry["title"]),
            ("og:description", parser.meta.get("og:description", ""), entry["description"]),
            ("og:url", parser.meta.get("og:url", ""), PREFIX + page_output(page).removesuffix("index.html")),
            ("og:image", parser.meta.get("og:image", ""), PREFIX + "social-card.png"),
        )
        for field, actual, expected in checks:
            if actual != expected:
                errors.append(f"built {field} mismatch for {page}: {actual!r} != {expected!r}")
    home = pages.get(site / "index.html")
    if home and not home.meta.get("google-site-verification"):
        errors.append("home page has no google-site-verification tag")
    if not (site / "social-card.png").is_file():
        errors.append("social image is not published")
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
    generated = {"404.html", "sitemap.xml", "robots.txt", "search.json", "stylesheets/extra.css", "social-card.png"}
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
        (root / "website/pages.toml").write_text('["index.md"]\ntitle = "Home"\ndescription = "Welcome"\n')
        tracked = [("README.md", root / "docs/install.md"), ("docs/install.md", root / "docs/install.md")]
        with patch(__name__ + ".tracked_markdown", return_value=tracked):
            try:
                stage(root, root / "website")
            except CheckError as error:
                assert "pages without metadata entries: install.md" in str(error)
            else:
                raise AssertionError("page without metadata was staged")

    entries = {
        "index.md": {"title": "Home", "description": "Welcome"},
        "api/README.md": {"title": "API", "description": "Reference"},
    }
    staged = set(entries)

    def rejected(message, action, *args):
        try:
            action(*args)
        except CheckError as error:
            if message not in str(error):
                raise AssertionError(f"expected {message!r}, got {error!r}")
            return
        raise AssertionError(f"planted defect was accepted: {message}")

    validate_entries(entries, staged)
    for message, changed in (
        ("pages without metadata entries: api/README.md", {"index.md": entries["index.md"]}),
        ("entries without pages: gone.md", entries | {"gone.md": {"title": "Gone", "description": "Other"}}),
        ("empty title for index.md", entries | {"index.md": {"description": "Welcome"}}),
        ("empty description for index.md", entries | {"index.md": {"title": "Home", "description": " "}}),
        ("duplicate title", entries | {"index.md": {"title": "API", "description": "Welcome"}}),
        ("duplicate title", entries | {"index.md": {"title": "api ", "description": "Welcome"}}),
        ("duplicate description", entries | {"index.md": {"title": "Home", "description": "Reference"}}),
    ):
        rejected(message, validate_entries, changed, staged)

    def page_html(entry, path, body):
        title, description = entry["title"], entry["description"]
        return (
            f'<head><title>{title} - rules_flutter</title><meta name="description" content="{description}">'
            f'<meta property="og:title" content="{title}"><meta property="og:description" content="{description}">'
            f'<meta property="og:url" content="{PREFIX}{path}">'
            f'<meta property="og:image" content="{PREFIX}social-card.png"></head><body>{body}</body>'
        )

    with tempfile.TemporaryDirectory() as temp:
        site = Path(temp) / "site"
        home = site / "index.html"
        api = site / "api/index.html"

        def fixture(home_href="#top"):
            shutil.rmtree(site, ignore_errors=True)
            api.parent.mkdir(parents=True)
            (site / "social-card.png").write_bytes(b"image")
            home.write_text(page_html(
                entries["index.md"], "",
                '<meta name="google-site-verification" content="token">'
                f'<svg><title>Diagram</title></svg><a id="top"></a><a href="{home_href}">home</a>',
            ))
            api.write_text(page_html(entries["api/README.md"], "api/", '<a id="good"></a><a href="#">self</a>'))

        def site_rejected(message, navigation=staged):
            rejected(message, check, site, staged, entries, navigation)

        fixture()
        check(site, staged, entries, staged)
        for message, href in (
            ("missing anchor", "api/#broken"),
            ("missing page", "nope/"),
            ("site-prefix escape", "/api/"),
            ("missing page", PREFIX + "nope/"),
            ("site-prefix escape", "https://sameri11.github.io/outside/"),
        ):
            fixture(href)
            site_rejected(message)
        for message, old, new in (
            ("built title mismatch", "<title>Home", "<title>Wrong"),
            ("built description mismatch", 'name="description" content="', 'name="description" content="Wrong '),
            ("built og:title mismatch", 'og:title" content="', 'og:title" content="Wrong '),
            ("built og:description mismatch", 'og:description" content="', 'og:description" content="Wrong '),
            ("built og:url mismatch", f'og:url" content="{PREFIX}', f'og:url" content="{PREFIX}wrong/'),
            ("built og:image mismatch", "social-card.png", "wrong.png"),
            ("no google-site-verification tag", "google-site-verification", "other"),
            ("duplicate meta key description", "</head>", '<meta name="description" content="Welcome"></head>'),
            ("duplicate meta key og:title", "</head>", '<meta property="og:title" content="Home"></head>'),
        ):
            fixture()
            text = home.read_text()
            assert old in text
            home.write_text(text.replace(old, new, 1))
            site_rejected(message)
        fixture()
        (site / "social-card.png").unlink()
        site_rejected("social image is not published")
        fixture()
        api.unlink()
        site_rejected("missing published pages")
        fixture()
        site_rejected("unlisted pages ['api/README.md']", {"index.md"})
        site_rejected("missing pages ['missing.md']", staged | {"missing.md"})
        (site / "rogue.txt").write_text("unexpected")
        site_rejected("unexpected published file")
        fixture()
        for page in (home, api):
            page.write_text("<main>no links</main>")
        site_rejected("no pages or links")
        shutil.rmtree(site)
        site.mkdir()
        site_rejected("no pages or links")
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
        staged, entries = stage()
        zensical = zensical_path(os.environ.get("VIRTUAL_ENV", ""))
        subprocess.run([str(zensical), "build", "--clean", "--strict"], cwd=WEBSITE, check=True)
        check(SITE, staged, entries)
    except (CheckError, subprocess.CalledProcessError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
