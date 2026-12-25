"""Reads statically modelable Gradle dependency declarations."""

load(":maven.bzl", "highest_versions")

_CLASSPATH = {
    "implementation": "all",
    "api": "all",
    "compileOnly": "all",
    "compileOnlyApi": "all",
    "runtimeOnly": "all",
    "debugImplementation": "debug",
    "debugApi": "debug",
    "debugCompileOnly": "debug",
    "debugCompileOnlyApi": "debug",
    "debugRuntimeOnly": "debug",
    "releaseImplementation": "release",
    "releaseApi": "release",
    "releaseCompileOnly": "release",
    "releaseCompileOnlyApi": "release",
    "releaseRuntimeOnly": "release",
}

def _normalize(text):
    """Comments become a space; raw strings become one-line strings; Kotlin's backticks go."""
    out = []
    quote = ""
    skip = 0
    state = ""  # "", "line", "block", or the raw string's three quotes
    for i in range(len(text)):
        if skip:
            skip -= 1
            continue
        c = text[i]
        three = text[i:i + 3]
        if state == "line":
            if c == "\n":
                state = ""
                out.append(c)
        elif state == "block":
            if three[:2] == "*/":
                state = ""
                skip = 1
                out.append(" ")
            elif c == "\n":
                out.append(c)
        elif state:
            if three == state:
                out.append(c)
                state = ""
                skip = 2
            else:
                out.append(" " if c in "\n\"'\\" else c)
        elif quote:
            out.append(c)
            if c == "\\":
                out.append(text[i + 1:i + 2])
                skip = 1
            elif c == quote or c == "\n":
                quote = ""
        elif three == "\"\"\"" or three == "'''":
            state = three
            skip = 2
            out.append(c)
        elif three[:2] == "//":
            state = "line"
        elif three[:2] == "/*":
            state = "block"
            skip = 1
        elif c != "`":
            if c == "\"" or c == "'":
                quote = c
            out.append(c)
    return "".join(out)

def _statements(text):
    """Split at newlines, `;` and braces, outside strings and parentheses."""
    out = []
    current = []
    quote = ""
    escaped = False
    depth = 0
    for c in text.elems():
        if quote:
            current.append(c)
            if escaped:
                escaped = False
            elif c == "\\":
                escaped = True
            elif c == quote or c == "\n":
                quote = ""
            continue
        if c == "\"" or c == "'":
            quote = c
        elif c == "(" or c == "[":
            depth += 1
        elif (c == ")" or c == "]") and depth:
            depth -= 1
        elif not depth and (c in ";{}" or (c == "\n" and "".join(current).rstrip()[-1:] != ",")):
            out.append("".join(current).strip())
            current = []
            continue
        current.append(" " if c == "\n" else c)
    out.append("".join(current).strip())
    return [s for s in out if s], depth == 0

def _is_constraint(statement):
    """Whether the statement calls a configuration or `add` on `constraints`."""
    quote = ""
    for i in range(len(statement)):
        c = statement[i]
        if quote:
            if c == quote:
                quote = ""
        elif c == "\"" or c == "'":
            quote = c
        elif c == "." and statement[:i].endswith("constraints"):
            before = statement[:i - len("constraints")][-1:]
            method = statement[i + 1:].replace("(", " ").split(" ")[0]
            if not (before.isalnum() or before == "_") and (method == "add" or method in _CLASSPATH):
                return True
    return False

def _mentions_configuration(statement):
    """Whether an unrecognized statement still calls or names a classpath configuration."""
    adds = [part for part in statement.replace("(", " ( ").replace(".", " ").split(" ") if part == "add"]
    word = ""
    quote = ""
    previous = ""
    for i in range(len(statement) + 1):
        c = statement[i:i + 1]
        if c and (c.isalnum() or c == "_"):
            word += c
            continue
        if word in _CLASSPATH:
            if adds:
                return True
            rest = statement[i:].strip()
            if quote:
                # "runtimeOnly" as a whole string, unless it only selects the configuration.
                if previous == quote and c == quote and "configurations" not in statement:
                    return True
            elif rest[:1] not in ["", "=", ".", ",", ")", ":", "]"]:
                return True
        word = ""
        previous = c
        if quote:
            if c == quote:
                quote = ""
        elif c == "\"" or c == "'":
            quote = c
    return False

def _is_call(argument, names):
    """Whether the whole argument is one call of `names`, optionally parenthesized."""
    s = argument.strip()
    if s.startswith("(") and _balanced(s) == len(s):
        s = s[1:-1].strip()
    for name in names:
        if s.startswith(name) and s[len(name):].strip().startswith("("):
            call = s[len(name):].strip()
            return _balanced(call) == len(call)
    return False

def _balanced(text):
    """End index of the parenthesis group opening at text[0], or -1."""
    depth = 0
    quote = ""
    for i in range(len(text)):
        c = text[i]
        if quote:
            if c == quote:
                quote = ""
        elif c == "\"" or c == "'":
            quote = c
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i + 1
    return -1

def _declaration(statement):
    """(configuration, argument text), or None when the statement declares nothing."""
    s = statement.rpartition("->")[2].strip()
    for configuration in _CLASSPATH:
        marker = "." + configuration
        at = s.rfind(marker)
        if at > 0:
            following = s[at + len(marker):at + len(marker) + 1]
            if following in ["(", " ", "\t"]:
                s = s[at + 1:]
                break
    for _ in range(8):
        s = s.strip()
        before = s
        for lead in ["else", "project.", "dependencies.", "this."]:
            if s.startswith(lead) and (lead[-1] == "." or s[len(lead):][:1] in ["", " ", "\t"]):
                s = s[len(lead):].strip()
        if s.startswith("if") and s[2:].strip().startswith("("):
            s = s[2:].strip()
            end = _balanced(s)
            s = s[end:].strip() if end != -1 else ""
        if s == before:
            break

    if s.startswith("add") and s[3:].strip().startswith("("):
        inner = s[3:].strip()
        if _balanced(inner) != len(inner):
            return None
        inner = inner[1:-1].strip()
        end = inner.find(inner[:1], 1) if inner[:1] in ["\"", "'"] else -1
        if end == -1 or not inner[end + 1:].strip().startswith(","):
            return None
        return inner[1:end], inner[end + 1:].strip()[1:].strip()
    if s[:1] in ["\"", "'"]:
        end = s.find(s[0], 1)
        if end != -1 and s[end + 1:].strip().startswith("("):
            return s[1:end], s[end + 1:].strip()
        return None
    end = len(s)
    for i in range(len(s)):
        if not (s[i].isalnum() or s[i] == "_"):
            end = i
            break
    name = s[:end]
    rest = s[end:]
    if not name or not rest or rest[0] not in " (\t":
        return None
    rest = rest.strip()
    if rest[:1] in ["=", ".", "{", ":"]:
        return None
    return name, rest

def _notations(argument, variables):
    """Every dependency string in a fully understood argument, else None."""
    s = argument.strip()
    if s.startswith("("):
        end = _balanced(s)
        if end == -1:
            return None
        if s[end:].strip():
            return None
        s = s[1:end - 1].strip()
    out = []
    for _ in range(50):
        s = s.strip()
        if s[:1] in ["\"", "'"]:
            end = s.find(s[0], 1)
            if end <= 1:
                return None
            out.append(s[1:end])
            s = s[end + 1:].strip()
        else:
            end = len(s)
            for i in range(len(s)):
                if not (s[i].isalnum() or s[i] == "_"):
                    end = i
                    break
            if s[:end] not in variables:
                return None
            out.append(variables[s[:end]])
            s = s[end:].strip()
        if not s or s.startswith("{"):
            return out
        if s[0] != ",":
            return None
        s = s[1:].strip()
        if not s or s.startswith("{"):
            return out
    return None

def _assignments(statement):
    """(name, operator, value) for every assignment outside strings and parentheses."""
    out = []
    quote = ""
    depth = 0
    for i in range(len(statement)):
        c = statement[i]
        if quote:
            if c == quote:
                quote = ""
        elif c == "\"" or c == "'":
            quote = c
        elif c in "([":
            depth += 1
        elif c in ")]":
            depth -= 1
        elif c == "=" and not depth:
            before = statement[max(i - 1, 0):i]
            if before in ["=", "!", "<", ">"] or statement[i + 1:i + 2] in ["=", ">", "~"]:
                continue
            compound = before in ["+", "-", "?"]
            name = statement[:i - 1 if compound else i].split(":")[0].strip().replace("\t", " ").replace(")", " ")
            out.append((name.split(" ")[-1].rpartition(".")[2], compound, statement[i + 1:].strip()))
    return out

def _literal_variables(text):
    """Variables bound once, or always alike, to one whole string literal."""
    variables = {}
    for statement in _statements(text)[0]:
        for name, compound, value in _assignments(statement):
            whole = not compound and len(value) >= 2 and value[0] in "\"'" and value.find(value[0], 1) == len(value) - 1 and "$" not in value
            value = value[1:-1] if whole else None
            variables[name] = value if name not in variables or variables[name] == value else None
    return variables

def _is_stdlib(coordinate):
    parts = coordinate.split(":")
    return parts[0] == "org.jetbrains.kotlin" and len(parts) > 1 and parts[1].startswith("kotlin-stdlib")

def merge_coordinates(coordinates, added):
    """Append coordinates, keeping the highest version per group:artifact.

    Args:
      coordinates: Existing ordered coordinates.
      added: New coordinates to merge.

    Returns:
      The updated coordinate list.
    """
    for coordinate in added:
        key = coordinate.rpartition(":")[0]
        same = [i for i, c in enumerate(coordinates) if c.rpartition(":")[0] == key]
        if not same:
            coordinates.append(coordinate)
        elif highest_versions([coordinates[same[0]], coordinate]) == [coordinate]:
            coordinates[same[0]] = coordinate
    return coordinates

def _strip_block(text, keyword):
    """Remove complete keyword blocks without matching text inside strings."""
    out = []
    quote = ""
    escaped = False
    index = 0
    for position in range(len(text)):
        if position < index:
            continue
        index = position
        char = text[index]
        if quote:
            out.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = ""
            index += 1
            continue
        if char in ["\"", "'"]:
            quote = char
            out.append(char)
            index += 1
            continue
        end_word = index + len(keyword)
        before = text[index - 1:index]
        after = text[end_word:end_word + 1]
        if text[index:end_word] != keyword or (before and (before.isalnum() or before == "_")) or (after and (after.isalnum() or after == "_")):
            out.append(char)
            index += 1
            continue
        brace = end_word
        for candidate in range(end_word, len(text)):
            if not text[candidate].isspace():
                break
            brace += 1
        if brace == len(text) or text[brace] != "{":
            out.append(char)
            index += 1
            continue
        depth = 0
        block_quote = ""
        block_escaped = False
        block_end = -1
        for position in range(brace, len(text)):
            block_char = text[position]
            if block_quote:
                if block_escaped:
                    block_escaped = False
                elif block_char == "\\":
                    block_escaped = True
                elif block_char == block_quote:
                    block_quote = ""
            elif block_char in ["\"", "'"]:
                block_quote = block_char
            elif block_char == "{":
                depth += 1
            elif block_char == "}":
                depth -= 1
                if depth == 0:
                    block_end = position + 1
                    break
        if block_end == -1:
            return "".join(out) + text[index:]
        index = block_end
    return "".join(out)

def _strip_buildscript(text):
    return _strip_block(text, "buildscript")

def _strip_constraints(text):
    return _strip_block(text, "constraints")

def _substitute(coordinate, variables):
    out = ""
    rest = coordinate
    for _ in range(10):
        at = rest.find("$")
        if at == -1:
            return out + rest
        out += rest[:at]
        rest = rest[at + 1:]
        if rest.startswith("{"):
            end = rest.find("}")
            if end == -1:
                return None
            name = rest[1:end]
            rest = rest[end + 1:]
        else:
            end = 0
            for position in range(len(rest)):
                if not (rest[position].isalnum() or rest[position] == "_"):
                    break
                end += 1
            name = rest[:end]
            rest = rest[end:]
        if name not in variables:
            return None
        out += variables[name]
    return None

def read_dependencies(text):
    """Read supported Gradle dependency declarations.

    Args:
      text: Gradle source text.

    Returns:
      All-mode, debug-only, release-only coordinates and unread statements.
    """
    clean = _normalize(text)

    # Variables may be set in buildscript; declarations there are not plugin inputs.
    variables = {k: v for k, v in _literal_variables(clean).items() if v != None}
    by_mode = {"all": [], "debug": [], "release": []}
    problems = []
    statements, balanced = _statements(_strip_constraints(_strip_buildscript(clean)))
    if not balanced:
        problems.append("(the file's parentheses or quotes could not be matched)")
    for statement in statements:
        if _is_constraint(statement):
            continue
        found = _declaration(statement)
        if found == None or found[0] not in _CLASSPATH:
            if _mentions_configuration(statement):
                problems.append(statement)
            continue
        configuration, argument = found

        # The rules_kotlin toolchain supplies stdlib.
        if _is_call(argument, ["kotlin"]) and argument.replace(" ", "").lstrip("(").startswith("kotlin(\"stdlib"):
            continue

        # Local jars carry no coordinate; a missing compile-only one fails in javac.
        if "compileonly" in configuration.lower() and _is_call(argument, ["files", "fileTree"]):
            continue
        notations = _notations(argument, variables)
        if notations == None:
            problems.append(statement)
            continue
        for notation in notations:
            if _is_stdlib(notation):
                continue
            resolved = _substitute(notation, variables)
            if resolved == None or resolved.count(":") != 2 or resolved.endswith(":"):
                problems.append(statement)
            elif not _is_stdlib(resolved):
                merge_coordinates(by_mode[_CLASSPATH[configuration]], [resolved])
    return by_mode["all"], by_mode["debug"], by_mode["release"], problems
