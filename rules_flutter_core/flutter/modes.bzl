"""Neutral Flutter build-mode names.

## MODES

```starlark
load("@rules_flutter_core//flutter:modes.bzl", "MODES")
```

The build modes the `@rules_flutter_core//flutter:mode` flag accepts: `"release"`, the default, and
`"debug"`. Use it to iterate over the modes or to validate a mode name; it is
a list of strings, not a target.
"""

load("//flutter/private:modes.bzl", _MODES = "MODES")

visibility("public")

MODES = _MODES
