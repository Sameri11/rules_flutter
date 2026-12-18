import json
import struct
import sys
import zipfile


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


apk = sys.argv[1]
expected = {sys.argv[2]}
with zipfile.ZipFile(apk) as archive:
    manifest = json.loads(archive.read("assets/flutter_assets/NativeAssetsManifest.json"))["native-assets"]
    for abi, architecture, machine in (
        ("armeabi-v7a", "arm", 40),
        ("arm64-v8a", "arm64", 183),
        ("x86_64", "x64", 62),
    ):
        entries = manifest[f"android_{architecture}"]
        names = {value[1] for value in entries.values() if value[0] == "absolute"}
        if names != {"liblink_fixture.so"}:
            raise AssertionError(f"{abi}: unexpected manifest libraries {names}")
        packaged = {
            entry.removeprefix(f"lib/{abi}/")
            for entry in archive.namelist()
            if entry.startswith(f"lib/{abi}/") and entry.endswith(".so")
        } - {"libapp.so", "libflutter.so", "libVkLayer_khronos_validation.so"}
        if packaged != names:
            raise AssertionError(f"{abi}: manifest libraries {names} differ from APK libraries {packaged}")
        library = archive.read(f"lib/{abi}/liblink_fixture.so")
        actual_machine = struct.unpack_from("<H", library, 18)[0]
        if actual_machine != machine:
            raise AssertionError(f"{abi}: expected e_machine {machine}, got {actual_machine}")
        if sys.argv[2] == "--debug":
            continue
        actual = exported_dynamic_symbols(library)
        if actual != expected:
            raise AssertionError(
                f"{abi}: expected only {sorted(expected)}, got {sorted(actual)}"
            )
