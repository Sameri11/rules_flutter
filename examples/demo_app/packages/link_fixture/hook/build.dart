import 'package:code_assets/code_assets.dart';
import 'package:hooks/hooks.dart';
import 'package:native_toolchain_c/native_toolchain_c.dart';

void main(List<String> args) => build(args, (input, output) async {
  await CBuilder.library(
    name: 'link_fixture',
    assetName: 'link_fixture.dart',
    sources: ['src/fixture.c'],
  ).run(
    input: input,
    output: output,
    routing: input.config.linkingEnabled
        ? [ToLinkHook(input.packageName)]
        : [const ToAppBundle()],
    linkModePreference: input.config.linkingEnabled
        ? LinkModePreference.static
        : LinkModePreference.dynamic,
  );
});
