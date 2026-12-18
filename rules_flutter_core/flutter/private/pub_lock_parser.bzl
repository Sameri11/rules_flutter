"""A minimal pubspec.lock / pubspec.yaml reader.

Pure Starlark with no Bazel API: the extension and the hub repository rule call
it, and //flutter/private:pub_lock_parser_test exercises it directly.

`pubspec.lock` is written by pub in one fixed shape, so this is a line reader for
that shape, not a YAML parser. Anything outside the shape fails with the line
number instead of being guessed at:

    packages:
      <name>:                       # indent 2
        dependency: "direct main"   # indent 4: scalar fields
        description:                # indent 4: nested map, or a scalar (sdk)
          name: <name>              # indent 6
          sha256: <hex>
          url: "https://pub.dev"
        source: hosted|sdk|path|git
        version: "1.2.3"
    sdks:
      dart: ">=3.0.0 <4.0.0"
"""

visibility(["//flutter"])

_LOWER_HEX = "0123456789abcdef"
_NAME_CHARS = "abcdefghijklmnopqrstuvwxyz0123456789_"
_VERSION_CHARS = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ.+-"

def native_hooks_supported(hooks_runner, code_assets):
    """Checks the native hooks APIs used by the runner.

    Args:
      hooks_runner: Locked hooks_runner version.
      code_assets: Locked code_assets version.

    Returns:
      True if both versions support the runner.
    """
    runner = hooks_runner.split(".")
    assets = code_assets.split(".")
    if len(runner) < 3 or not assets or not runner[0] or not runner[1] or not assets[0]:
        return False
    for part in [runner[0], runner[1], assets[0]]:
        if not all([c in "0123456789" for c in part.elems()]):
            return False
    major = int(runner[0])
    minor = int(runner[1])
    if major == 1 and minor == 6 and runner[2].split("+")[0].startswith("0-"):
        return False
    return (major > 1 or (major == 1 and minor >= 6)) and int(assets[0]) >= 2

def _die(where, message, line):
    fail("{}: {}: {}".format(where, message, repr(line)))

def _scalar(raw, where, line):
    """A YAML scalar as pub writes it: plain, "double" or 'single' quoted."""
    v = raw.strip()
    if v == "":
        return ""
    first = v[0]
    if first == '"':
        if len(v) < 2 or v[-1] != '"':
            _die(where, "unterminated double-quoted scalar", line)
        body = v[1:-1]
        out = []
        skip = False
        for i in range(len(body)):
            if skip:
                skip = False
                continue
            c = body[i]
            if c == "\\":
                if i + 1 >= len(body) or body[i + 1] not in ['"', "\\", "/"]:
                    _die(where, "unsupported escape sequence", line)
                out.append(body[i + 1])
                skip = True
            elif c == '"':
                _die(where, "unescaped quote inside scalar", line)
            else:
                out.append(c)
        return "".join(out)
    if first == "'":
        if len(v) < 2 or v[-1] != "'":
            _die(where, "unterminated single-quoted scalar", line)
        return v[1:-1].replace("''", "'")
    if first in "[{|>&*!%@`":
        _die(where, "unsupported YAML construct", line)
    comment = v.find(" #")
    if comment >= 0:
        v = v[:comment].rstrip()
    return v

def _all_in(text, alphabet):
    for i in range(len(text)):
        if text[i] not in alphabet:
            return False
    return True

def parse_pubspec_lock(text):
    """Reads pub's lockfile shape into `{"packages": {name: fields}, "sdks": {}}`.

    Each package is its scalar fields plus `description`: a dict for the nested
    form (hosted, path, git) or a string for the inline form (sdk).

    Args:
      text: contents of a pubspec.lock.

    Returns:
      The parsed lock.
    """
    packages = {}
    sdks = {}
    section = ""
    package = ""
    in_description = False
    lines = text.split("\n")
    for n in range(len(lines)):
        where = "pubspec.lock:{}".format(n + 1)
        raw = lines[n].rstrip("\r")
        rest = raw.lstrip(" ")
        if rest == "" or rest.startswith("#"):
            continue
        if rest[0] == "\t":
            _die(where, "tab indentation", raw)
        indent = len(raw) - len(rest)
        key, colon, value = rest.partition(":")
        if colon == "" or key == "" or key[0] in "\"'":
            _die(where, "expected an unquoted `key: value` line", raw)

        if indent == 0:
            in_description = False
            package = ""
            if key not in ["packages", "sdks"]:
                _die(where, "unknown top-level key", raw)
            if value.strip() not in ["", "{}"]:
                _die(where, "unsupported inline value for a section", raw)
            section = key
        elif section == "packages" and indent == 2:
            if value.strip() != "":
                _die(where, "package entry must be a bare `name:`", raw)
            if key in packages:
                _die(where, "duplicate package", raw)
            package = key
            packages[package] = {}
            in_description = False
        elif section == "packages" and indent == 4 and package != "":
            fields = packages[package]
            if key in fields:
                _die(where, "duplicate field", raw)
            if key == "description" and value.strip() == "":
                fields["description"] = {}
                in_description = True
            else:
                fields[key] = _scalar(value, where, raw)
                in_description = False
        elif section == "packages" and indent == 6 and in_description:
            description = packages[package]["description"]
            if key in description:
                _die(where, "duplicate description field", raw)
            description[key] = _scalar(value, where, raw)
        elif section == "sdks" and indent == 2:
            sdks[key] = _scalar(value, where, raw)
        else:
            _die(where, "unexpected indentation or structure", raw)
    return {"packages": packages, "sdks": sdks}

def _check_name(name, what):
    if name == "" or not _all_in(name, _NAME_CHARS) or name[0].isdigit():
        fail("pubspec.lock: {} {} is not a valid package name".format(what, repr(name)))

def _check_version(name, version):
    if version == "" or not _all_in(version, _VERSION_CHARS):
        fail("pubspec.lock: package {} has an unusable version {}".format(name, repr(version)))

def git_package_path_segments(name, path):
    """Returns normalized path segments, rejecting paths outside the checkout.

    Args:
      name: pub package name for diagnostic messages.
      path: relative package path recorded in the lock.

    Returns:
      Normalized path segments rooted at the Git checkout.
    """
    if path.startswith("/") or "\\" in path or (len(path) > 1 and path[1] == ":"):
        fail("pubspec.lock: git package {} has unsafe path {}".format(name, repr(path)))
    segments = []
    for segment in path.split("/"):
        if segment in ["", "."]:
            continue
        if segment == "..":
            fail("pubspec.lock: git package {} has unsafe path {}".format(name, repr(path)))
        segments.append(segment)
    return segments

def resolve_lock(text):
    """Classifies lock entries; git entries use pub's resolved commit pin.

    `direct` distinguishes packages selected by the root pubspec from transitive
    entries; it affects only the test dependency kernel. This parser does not
    access the network.

    Args:
      text: contents of a pubspec.lock.

    Returns:
      Hosted, git, SDK, and path dependency records, each sorted by package name.
    """
    parsed = parse_pubspec_lock(text)
    hosted = []
    git = []
    sdk = []
    path = []
    for name in sorted(parsed["packages"].keys()):
        package = parsed["packages"][name]
        _check_name(name, "entry")
        source = package.get("source", "")
        version = package.get("version", "")
        description = package.get("description")
        direct = package.get("dependency", "") in ["direct main", "direct dev"]
        if source == "hosted":
            if type(description) != "dict":
                fail("pubspec.lock: hosted package {} has no description map".format(name))
            if description.get("name") != name:
                fail("pubspec.lock: hosted package {} names {} in its description".format(name, repr(description.get("name"))))
            sha = description.get("sha256", "")
            if len(sha) != 64 or not _all_in(sha, _LOWER_HEX):
                fail("pubspec.lock: hosted package {} has no usable sha256 (got {}); refusing to fetch an unpinned archive".format(name, repr(sha)))
            url = description.get("url", "").rstrip("/")
            if not url.startswith("https://"):
                fail("pubspec.lock: hosted package {} has non-https server {}".format(name, repr(url)))
            _check_version(name, version)
            hosted.append({"name": name, "version": version, "sha256": sha, "url": url, "direct": direct})
        elif source == "sdk":
            if description != "flutter":
                fail("pubspec.lock: sdk package {} comes from sdk {} (only flutter is modelled)".format(name, repr(description)))
            sdk.append({"name": name, "version": version, "direct": direct})
        elif source == "path":
            if type(description) != "dict" or description.get("relative") != "true":
                fail("pubspec.lock: path package {} must be a relative path dependency".format(name))
            path.append({"name": name, "version": version, "path": description.get("path", ""), "direct": direct})
        elif source == "git":
            if type(description) != "dict":
                fail("pubspec.lock: git package {} has no description map".format(name))
            url = description.get("url", "")
            commit = description.get("resolved-ref", "")
            package_path = description.get("path", ".")
            colon = url.find(":")
            slash = url.find("/")
            scp_like = colon > 1 and (slash < 0 or colon < slash)
            if not url or url.startswith("file:") or ("://" not in url and not scp_like):
                fail("pubspec.lock: git package {} has unsupported local URL {}".format(name, repr(url)))
            _check_version(name, version)
            if len(commit) != 40 or not _all_in(commit, _LOWER_HEX):
                fail("pubspec.lock: git package {} has unusable resolved-ref {}".format(name, repr(commit)))
            segments = git_package_path_segments(name, package_path)
            package_path = "/".join(segments) if segments else "."
            git.append({"name": name, "version": version, "url": url, "commit": commit, "path": package_path, "direct": direct})
        else:
            fail("pubspec.lock: package {} has unknown source {}".format(name, repr(source)))
    return {"hosted": hosted, "git": git, "sdk": sdk, "path": path}

def pubspec_sdk_constraint(text):
    """`environment.sdk` as written, or "" when absent.

    Handles the block form and the one-line flow form. Anything else under
    `environment:` fails rather than being guessed at.

    Args:
      text: contents of a pubspec.yaml.

    Returns:
      The constraint string.
    """
    lines = text.split("\n")
    for n in range(len(lines)):
        line = lines[n].rstrip("\r")
        if not line.startswith("environment:"):
            continue
        head = line[len("environment:"):].strip()
        if head.startswith("#"):
            head = ""
        if head != "":
            if not (head.startswith("{") and head.endswith("}")):
                _die("pubspec.yaml", "unsupported `environment:` form", line)
            for item in head[1:-1].split(","):
                k, _, v = item.partition(":")
                if k.strip() == "sdk":
                    return _scalar(v, "pubspec.yaml", line)
            return ""
        block_indent = -1
        for m in range(n + 1, len(lines)):
            inner = lines[m].rstrip("\r")
            stripped = inner.lstrip(" ")
            if stripped == "" or stripped.startswith("#"):
                continue
            indent = len(inner) - len(stripped)
            if indent == 0:
                break
            if block_indent < 0:
                block_indent = indent
            if indent != block_indent:
                continue
            k, _, v = stripped.partition(":")
            if k.strip() == "sdk":
                return _scalar(v, "pubspec.yaml", inner)
        return ""
    return ""

def _lower_bound(constraint):
    """[major, minor] of the constraint's lower bound, or None when unbounded."""
    c = constraint.strip()
    for op in [">= ", "> ", "<= ", "< "]:
        c = c.replace(op, op.strip())
    c = c.split("||")[0].strip()
    if c == "" or c == "any" or c[0] == "<":
        return None
    if c[0] == "^":
        v = c[1:]
    elif c.startswith(">="):
        v = c[2:].split(" ")[0]
    elif c[0] == ">":
        v = c[1:].split(" ")[0]
    elif c[0].isdigit():
        v = c.split(" ")[0]
    else:
        fail("pubspec.yaml: unsupported SDK constraint {}".format(repr(constraint)))
    core = v.split("+")[0].split("-")[0]
    parts = core.split(".")
    if len(parts) < 2 or not parts[0].isdigit() or not parts[1].isdigit():
        fail("pubspec.yaml: unsupported SDK constraint {}".format(repr(constraint)))
    return [int(parts[0]), int(parts[1])]

def language_version(pubspec_text):
    """The package's Dart language version as pub records it.

    Lower bound of `environment.sdk`, major.minor; a constraint with no lower
    bound gets pub's default, 2.7.

    Args:
      pubspec_text: contents of a pubspec.yaml.

    Returns:
      The language version as `major.minor`.
    """
    bound = _lower_bound(pubspec_sdk_constraint(pubspec_text))
    if bound == None:
        return "2.7"
    return "{}.{}".format(bound[0], bound[1])

def pubspec_version(pubspec_text):
    """The top-level `version:` of a pubspec.yaml, or "0.0.0" (SDK packages).

    Args:
      pubspec_text: contents of a pubspec.yaml.

    Returns:
      The version string.
    """
    for raw in pubspec_text.split("\n"):
        if raw.startswith("version:"):
            return raw[len("version:"):].split("#")[0].strip().strip("\"'")
    return "0.0.0"

def pubspec_dependencies(pubspec_text, section = "dependencies"):
    """Sorted names in a pubspec's top-level `<section>:` block mapping.

    Only block style is supported (`dependencies: {}` is the empty flow form);
    anything else fails closed.

    Args:
      pubspec_text: contents of a pubspec.yaml.
      section: the top-level key to read.

    Returns:
      The sorted dependency names.
    """
    names = []
    inside = False
    child_indent = -1
    for raw in pubspec_text.split("\n"):
        line = raw.rstrip()
        stripped = line.lstrip(" ")
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(stripped)
        if indent == 0:
            inside = False
            if stripped.startswith(section + ":"):
                rest = stripped[len(section) + 1:].split("#")[0].strip()
                if rest == "":
                    inside = True
                    child_indent = -1
                elif rest != "{}":
                    fail("pubspec.yaml: unsupported flow-style `{}` value: {}".format(section, rest))
            continue
        if not inside:
            continue
        if child_indent == -1:
            child_indent = indent
        if indent == child_indent:
            names.append(stripped.split(":")[0].strip().strip("\"'"))
    return sorted(names)

def pubspec_workspace(pubspec_text):
    """Returns literal paths in a top-level `workspace:` list.

    Args:
        pubspec_text: Contents of the root pubspec.yaml.

    Returns:
        The workspace member paths in declaration order.
    """
    members = []
    inside = False
    child_indent = -1
    for raw in pubspec_text.split("\n"):
        line = raw.rstrip()
        stripped = line.lstrip(" ")
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(stripped)
        if indent == 0:
            inside = False
            if stripped == "workspace:":
                inside = True
                child_indent = -1
            continue
        if not inside:
            continue
        if child_indent == -1:
            child_indent = indent
        if indent == child_indent:
            if not stripped.startswith("- "):
                fail("pubspec.yaml: unsupported workspace entry {}".format(repr(stripped)))
            path = stripped[2:].split(" #")[0].strip().strip("\"'")
            if not path or any([glob_char in path for glob_char in ["*", "?", "[", "{"]]):
                fail("pubspec.yaml: workspace entries must be literal paths (glob entries are unsupported), got {}".format(repr(path)))
            members.append(path)
    return members

def _yaml_scalar(value):
    value = value.split(" #")[0].strip()
    if len(value) >= 2 and value[0] in "\"'" and value[-1] == value[0]:
        value = value[1:-1]
    return value

def pubspec_flutter_plugins(pubspec_text):
    """Returns Flutter plugin metadata as `(implements, platform_map)`.

    Args:
      pubspec_text: Contents of a pubspec.yaml.

    Returns:
      The flutter.plugin.implements value (or empty string) and a mapping from
      platform name to its scalar metadata fields.
    """
    stack = []
    platforms = {}
    implements = ""
    for raw in pubspec_text.split("\n"):
        line = raw.rstrip()
        stripped = line.lstrip(" ")
        if not stripped or stripped.startswith("#") or stripped.startswith("- "):
            continue
        indent = len(line) - len(stripped)
        if ":" not in stripped:
            continue
        key, _, value = stripped.partition(":")
        key = _yaml_scalar(key)
        value = value.strip()
        for _ in range(len(stack)):
            if stack and stack[-1][0] >= indent:
                stack.pop()
        path = [s[1] for s in stack]
        if path == ["flutter", "plugin"] and key == "implements" and value != "":
            implements = _yaml_scalar(value)
        elif path == ["flutter", "plugin", "platforms"] and (value == "" or value.startswith("#")):
            platforms[key] = {}
        elif path == ["flutter", "plugin", "platforms"] and value.startswith("{"):
            if not value.endswith("}"):
                fail("pubspec.yaml: unsupported multi-line flow map for {} plugin: {}".format(key, value))
            platform_info = {}
            for pair in value[1:-1].split(","):
                field, _, field_value = pair.partition(":")
                if field.strip():
                    platform_info[_yaml_scalar(field)] = _yaml_scalar(field_value)
            platforms[key] = platform_info
        elif len(path) == 4 and path[:3] == ["flutter", "plugin", "platforms"] and value != "":
            platforms[path[3]][key] = _yaml_scalar(value)
        if value == "" or value.startswith("#"):
            stack.append((indent, key))
    return implements, platforms

def pubspec_dart_plugins(pubspec_text, name):
    """Returns Dart plugin classes by native operating system."""
    platforms = ["android", "ios", "linux", "macos", "windows"]
    _, metadata = pubspec_flutter_plugins(pubspec_text)
    return {
        platform: (
            _yaml_scalar(info["dartPluginClass"]),
            _yaml_scalar(info.get("dartFileName", "{}.dart".format(name))),
        )
        for platform, info in metadata.items()
        if platform in platforms and info.get("dartPluginClass")
    }
