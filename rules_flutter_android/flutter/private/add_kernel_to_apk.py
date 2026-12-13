"""Copy an APK and append the Flutter JIT kernel to it, stored uncompressed.

Every existing byte is copied unchanged; only the kernel's local record, its
central-directory record and the end record are written, with fixed field
values. zipfile's writer re-encodes the existing central directory differently
across Python versions, so it is used only for reading. The entry takes the
APK's first timestamp, so the result depends only on the inputs.
"""

import struct
import sys
import zipfile
import zlib

_ENTRY = b"assets/flutter_assets/kernel_blob.bin"
_LOCAL = struct.Struct("<4s2B4HL2L2H")
_CENTRAL = struct.Struct("<4s4B4HL2L5HLL")
_END = struct.Struct("<4s4H2LH")
_ZIP64_LOCATOR = b"PK\x06\x07"
_VERSION = 20
_EXTERNAL_ATTR = 0o600 << 16
_MAX_ENTRIES = 0xFFFF
_MAX_OFFSET = 0xFFFFFFFF
_CHUNK = 1 << 20


def _fail(apk, reason):
    sys.exit("{}: {}".format(apk, reason))


def _has_zip64_extra(extra):
    while len(extra) >= 4:
        tag, size = struct.unpack("<HH", extra[:4])
        if tag == 1:
            return True
        extra = extra[4 + size:]
    return False


def _copy(source, target, size):
    while size:
        chunk = source.read(min(size, _CHUNK))
        if not chunk:
            raise EOFError("unexpected end of input")
        target.write(chunk)
        size -= len(chunk)


def _local_header(dos_time, dos_date, crc, size):
    return _LOCAL.pack(
        b"PK\x03\x04", _VERSION, 0, 0, zipfile.ZIP_STORED, dos_time, dos_date,
        crc, size, size, len(_ENTRY), 0,
    ) + _ENTRY


def _central_header(dos_time, dos_date, crc, size, offset):
    return _CENTRAL.pack(
        b"PK\x01\x02", _VERSION, 0, _VERSION, 0, 0, zipfile.ZIP_STORED,
        dos_time, dos_date, crc, size, size, len(_ENTRY), 0, 0, 0, 0,
        _EXTERNAL_ATTR, offset,
    ) + _ENTRY


def main(apk_in, kernel, apk_out):
    with zipfile.ZipFile(apk_in) as apk:
        if apk.comment:
            _fail(apk_in, "has a ZIP comment")
        if _ENTRY.decode() in apk.NameToInfo:
            _fail(apk_in, "already contains {}".format(_ENTRY.decode()))
        if any(_has_zip64_extra(info.extra) for info in apk.infolist()):
            _fail(apk_in, "is a ZIP64 archive")
        year, month, day, hour, minute, second = apk.infolist()[0].date_time
    dos_time = hour << 11 | minute << 5 | second // 2
    dos_date = (year - 1980) << 9 | month << 5 | day

    with open(apk_in, "rb") as source, open(apk_out, "wb") as target:
        source.seek(0, 2)
        end_offset = source.tell() - _END.size
        source.seek(end_offset)
        (signature, disk, cd_disk, disk_entries, entries, cd_size, cd_offset,
         comment_size) = _END.unpack(source.read(_END.size))
        if signature != b"PK\x05\x06" or comment_size:
            _fail(apk_in, "does not end with an end-of-central-directory record")
        source.seek(max(end_offset - 20, 0))
        if source.read(4) == _ZIP64_LOCATOR:
            _fail(apk_in, "is a ZIP64 archive")
        if disk or cd_disk or disk_entries != entries:
            _fail(apk_in, "is a multi-disk archive")
        if entries + 1 >= _MAX_ENTRIES:
            _fail(apk_in, "would need ZIP64 for one more entry")
        if cd_offset + cd_size != end_offset:
            _fail(apk_in, "has data between the central directory and the end record")

        source.seek(0)
        _copy(source, target, cd_offset)
        target.write(_local_header(dos_time, dos_date, 0, 0))
        crc = 0
        size = 0
        with open(kernel, "rb") as data:
            for chunk in iter(lambda: data.read(_CHUNK), b""):
                crc = zlib.crc32(chunk, crc)
                size += len(chunk)
                target.write(chunk)
        new_cd_offset = target.tell()
        new_cd_size = cd_size + _CENTRAL.size + len(_ENTRY)
        if size >= _MAX_OFFSET or new_cd_offset + new_cd_size >= _MAX_OFFSET:
            _fail(apk_out, "would need ZIP64 for the kernel")
        target.seek(cd_offset)
        target.write(_local_header(dos_time, dos_date, crc, size))
        target.seek(new_cd_offset)
        _copy(source, target, cd_size)
        target.write(_central_header(dos_time, dos_date, crc, size, cd_offset))
        target.write(_END.pack(
            b"PK\x05\x06", 0, 0, entries + 1, entries + 1, new_cd_size,
            new_cd_offset, 0,
        ))


if __name__ == "__main__":
    main(*sys.argv[1:])
