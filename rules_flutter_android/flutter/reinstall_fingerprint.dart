import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

void main(List<String> args) {
  final apk = File(args[0]).openSync();
  try {
    final length = apk.lengthSync();
    final tailLength = length < 65557 ? length : 65557;
    apk.setPositionSync(length - tailLength);
    final tail = apk.readSync(tailLength);
    final view = ByteData.sublistView(tail);
    var end = tail.length - 22;
    while (end >= 0 && view.getUint32(end, Endian.little) != 0x06054b50) {
      end--;
    }
    if (end < 0) throw const FormatException('ZIP end record missing');
    final count = view.getUint16(end + 10, Endian.little);
    final offset = view.getUint32(end + 16, Endian.little);
    apk.setPositionSync(offset);
    final entries = <String>[];
    for (var i = 0; i < count; i++) {
      final header = apk.readSync(46);
      final h = ByteData.sublistView(header);
      if (h.getUint32(0, Endian.little) != 0x02014b50) {
        throw const FormatException('ZIP central directory malformed');
      }
      final nameLength = h.getUint16(28, Endian.little);
      final extraLength = h.getUint16(30, Endian.little);
      final commentLength = h.getUint16(32, Endian.little);
      final name = utf8.decode(apk.readSync(nameLength));
      apk.setPositionSync(apk.positionSync() + extraLength + commentLength);
      if (!name.startsWith('assets/flutter_assets/') && !name.startsWith('META-INF/')) {
        entries.add('$name\t${h.getUint32(16, Endian.little)}\t${h.getUint32(24, Endian.little)}');
      }
    }
    entries.sort();
    File(args[1]).writeAsStringSync('${entries.join('\n')}\n');
  } finally {
    apk.closeSync();
  }
}
