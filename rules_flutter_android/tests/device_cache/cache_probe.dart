import 'dart:io' as io;

import 'package:file/local.dart';
import 'package:flutter_tools/src/cache.dart';
import 'package:flutter_tools/src/flutter_cache.dart';
import 'package:flutter_tools/src/base/platform.dart';
import 'package:process/process.dart';

Future<void> main(List<String> args) async {
  const fs = LocalFileSystem();
  final cache = Cache.test(
    rootOverride: fs.directory(args.single),
    fileSystem: fs,
    platform: const LocalPlatform(),
    processManager: const LocalProcessManager(),
  );
  final artifact = AndroidGenSnapshotArtifacts(cache, platform: const LocalPlatform());
  if (!await artifact.isUpToDate(fs)) {
    io.stderr.writeln('Device cache is not up to date according to Flutter');
    io.exitCode = 1;
  }
}
