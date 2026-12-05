import 'dart:ffi';
import 'dart:io';

final libc = DynamicLibrary.process();
final getpgrp = libc.lookupFunction<Int32 Function(), int Function()>('getpgrp');
final tcgetpgrp = libc.lookupFunction<Int32 Function(Int32), int Function(int)>('tcgetpgrp');
final tcsetpgrp = libc.lookupFunction<Int32 Function(Int32, Int32), int Function(int, int)>('tcsetpgrp');
final signal = libc.lookupFunction<Pointer<Void> Function(Int32, Pointer<Void>), Pointer<Void> Function(int, Pointer<Void>)>('signal');

Future<void> main(List<String> args) async {
  final interrupts = ProcessSignal.sigint.watch().listen((_) {});
  signal(22, Pointer<Void>.fromAddress(1));
  final old = tcgetpgrp(0);
  if (old < 0 || tcsetpgrp(0, getpgrp()) != 0) {
    throw StateError('Unable to claim the terminal foreground');
  }
  for (final sig in [ProcessSignal.sigterm, ProcessSignal.sighup]) {
    sig.watch().listen((signal) {
      tcsetpgrp(0, old);
      exit(128 + signal.signalNumber);
    });
  }
  try {
    final process = await Process.start(args.first, args.sublist(1), mode: ProcessStartMode.inheritStdio);
    exitCode = await process.exitCode;
  } finally {
    if (tcsetpgrp(0, old) != 0) {
      stderr.writeln('Unable to restore the terminal foreground');
      exitCode = 1;
    }
    await interrupts.cancel();
  }
}
