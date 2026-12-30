"""Neutral Flutter build-mode names.

## MODES

Flutter runtime modes accepted by the mode flag: release and debug.
"""

load("//flutter/private:modes.bzl", _MODES = "MODES")

visibility("public")

MODES = _MODES
