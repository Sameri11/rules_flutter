import os
import struct
import sys
import zipfile


def apk_runfile(package, target):
    apk_name = f"{target}_unsigned.apk"
    manifest = os.environ.get("RUNFILES_MANIFEST_FILE")
    if manifest:
        with open(manifest, encoding="utf-8") as entries:
            for line in entries:
                runfile, resolved = line.rstrip("\\n").split(" ", 1)
                if runfile.endswith(f"/{package}/{apk_name}"):
                    return resolved
    for root, _, files in os.walk(os.environ["TEST_SRCDIR"]):
        if apk_name in files and root.endswith(f"/{package}"):
            return os.path.join(root, apk_name)
    raise AssertionError(f"{package}/{apk_name} not present in test runfiles")


def exported_dynamic_symbols(data):
    if data[:4] != b"\x7fELF" or data[5] != 1:
        raise AssertionError("expected a little-endian ELF library")
    elf_class = data[4]
    if elf_class == 2:
        section_offset = struct.unpack_from("<Q", data, 40)[0]
        section_size, section_count = struct.unpack_from("<HH", data, 58)
        section_format = "<IIQQQQIIQQ"
        symbol_format = "<IBBHQQ"
    elif elf_class == 1:
        section_offset = struct.unpack_from("<I", data, 32)[0]
        section_size, section_count = struct.unpack_from("<HH", data, 46)
        section_format = "<IIIIIIIIII"
        symbol_format = "<IIIBBH"
    else:
        raise AssertionError(f"unsupported ELF class {elf_class}")
    sections = [
        struct.unpack_from(section_format, data, section_offset + i * section_size)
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
            symbol = struct.unpack_from(symbol_format, data, position)
            name, info, index = (
                (symbol[0], symbol[1], symbol[3])
                if elf_class == 2
                else (symbol[0], symbol[3], symbol[5])
            )
            if name and info >> 4 in (1, 2) and index:
                end = strings.index(0, name)
                symbols.add(strings[name:end].decode())
    return symbols


apk = apk_runfile(sys.argv[1], sys.argv[2])
expected = {sys.argv[3]}
with zipfile.ZipFile(apk) as archive:
    for abi in ("armeabi-v7a", "arm64-v8a", "x86_64"):
        library = archive.read(f"lib/{abi}/liblink_fixture.so")
        actual = exported_dynamic_symbols(library)
        if actual != expected:
            raise AssertionError(
                f"{abi}: expected only {sorted(expected)}, got {sorted(actual)}"
            )
