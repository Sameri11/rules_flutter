import 'dart:convert';
import 'dart:ffi';
import 'dart:io';

final libc = DynamicLibrary.process();
final open = libc.lookupFunction<Int32 Function(Pointer<Uint8>, Int32), int Function(Pointer<Uint8>, int)>('open');
final close = libc.lookupFunction<Int32 Function(Int32), int Function(int)>('close');
final getpgrp = libc.lookupFunction<Int32 Function(), int Function()>('getpgrp');
final tcgetpgrp = libc.lookupFunction<Int32 Function(Int32), int Function(int)>('tcgetpgrp');
final tcsetpgrp = libc.lookupFunction<Int32 Function(Int32, Int32), int Function(int, int)>('tcsetpgrp');
final signal = libc.lookupFunction<Pointer<Void> Function(Int32, Pointer<Void>), Pointer<Void> Function(int, Pointer<Void>)>('signal');
final malloc = libc.lookupFunction<Pointer<Uint8> Function(IntPtr), Pointer<Uint8> Function(int)>('malloc');
final free = libc.lookupFunction<Void Function(Pointer<Uint8>), void Function(Pointer<Uint8>)>('free');

void main(List<String> args) {
  if (args.first == 'noop') return;
  final bytes = utf8.encode(args[1]);
  final path = malloc(bytes.length + 1);
  path.asTypedList(bytes.length + 1).setAll(0, [...bytes, 0]);
  final fd = open(path, 2);
  free(path);
  if (fd < 0) throw StateError('open failed');
  signal(22, Pointer<Void>.fromAddress(1)); // SIGTTOU on Darwin; Linux uses 22 too.
  final old = tcgetpgrp(fd);
  final target = args[0] == 'handoff' ? getpgrp() : int.parse(args[2]);
  if (tcsetpgrp(fd, target) != 0) throw StateError('tcsetpgrp failed');
  close(fd);
  stdout.writeln(old);
}
