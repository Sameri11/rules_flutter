#!/usr/bin/env bash
set -euo pipefail
runfiles="${TEST_SRCDIR}/${TEST_WORKSPACE}"
python3 "${runfiles}/$3" "${runfiles}/$1" "${runfiles}/$2"
