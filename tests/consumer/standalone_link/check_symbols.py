import os
import struct
import sys
import zipfile


def apk_runfile():
    manifest = os.environ.get("RUNFILES_MANIFEST_FILE")
    if manifest:
        with open(manifest, encoding="utf-8") as entries:
            for line in entries:
                runfile, resolved = line.rstrip("\\n").split(" ", 1)
                if runfile.endswith("/standalone_link/apk_unsigned.apk"):
                    return resolved
    for root, _, files in os.walk(os.environ["TEST_SRCDIR"]):
        if "apk_unsigned.apk" in files and root.endswith("/standalone_link"):
            return os.path.join(root, "apk_unsigned.apk")
    raise AssertionError("unsigned APK not present in test runfiles")


def exported_dynamic_symbols(data):
    if data[:4] != b"\x7fELF" or data[4:6] != b"\x02\x01":
        raise AssertionError("expected a little-endian ELF64 library")
    section_offset = struct.unpack_from("<Q", data, 40)[0]
    section_size, section_count = struct.unpack_from("<HH", data, 58)
    sections = [
        struct.unpack_from("<IIQQQQIIQQ", data, section_offset + i * section_size)
        for i in range(section_count)
    ]
    symbols = set()
    for section in sections:
        section_type, offset, size, link, entry_size = (
            section[1], section[4], section[5], section[6], section[9]
        )
        if section_type != 11:
            continue
        strings_section = sections[link]
        strings = data[strings_section[4] : strings_section[4] + strings_section[5]]
        for position in range(offset, offset + size, entry_size):
            name, info, _, index, _, _ = struct.unpack_from("<IBBHQQ", data, position)
            if name and info >> 4 in (1, 2) and index:
                end = strings.index(0, name)
                symbols.add(strings[name:end].decode())
    return symbols


apk = apk_runfile()
with zipfile.ZipFile(apk) as archive:
    library = archive.read("lib/arm64-v8a/liblink_fixture.so")
actual = exported_dynamic_symbols(library)
expected = {"retained_alpha"}
if actual != expected:
    raise AssertionError(f"expected only {sorted(expected)}, got {sorted(actual)}")
