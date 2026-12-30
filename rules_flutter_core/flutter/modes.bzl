"""Neutral Flutter build-mode names."""

load("//flutter/private:modes.bzl", _MODES = "MODES")

visibility("public")

#: Flutter runtime modes accepted by the mode flag: release and debug.
MODES = _MODES
