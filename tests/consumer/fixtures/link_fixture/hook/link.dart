import 'dart:convert';
import 'dart:io';

import 'package:code_assets/code_assets.dart';
import 'package:hooks/hooks.dart';
import 'package:native_toolchain_c/native_toolchain_c.dart';
import 'package:record_use/record_use.dart';

const method = Method(
  'select',
  Class('LinkFixture', Library('package:link_fixture/link_fixture.dart')),
);

void main(List<String> args) => link(args, (input, output) async {
  final recordings = Recordings.fromJson(
    jsonDecode(await File.fromUri(input.recordedUsagesFile!).readAsString())
        as Map<String, Object?>,
  );
  final symbols = <String>[];
  for (final call in recordings.calls[method] ?? []) {
    switch (call) {
      case CallWithArguments(positionalArguments: [
          StringConstant(value: final value),
          ...,
        ]):
        symbols.add('retained_$value');
      case _:
        throw StateError('Expected a constant fixture selection');
    }
  }
  await CLinker.library(
    name: 'link_fixture',
    assetName: 'link_fixture.dart',
    linkerOptions: LinkerOptions.treeshake(symbolsToKeep: symbols),
  ).run(
    input: input,
    output: output,
    sources: input.assets.code
        .map((asset) => asset.file!.toFilePath())
        .toSet()
        .toList(),
  );
});
