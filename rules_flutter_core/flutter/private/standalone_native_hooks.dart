import 'dart:collection';
import 'dart:convert';
import 'dart:io';

import 'package:code_assets/code_assets.dart';
import 'package:file/local.dart';
import 'package:hooks_runner/hooks_runner.dart';
import 'package:logging/logging.dart';
import 'package:package_config/package_config.dart';
import 'package:yaml/yaml.dart';

const _architectures = {
  'armeabi-v7a': Architecture.arm,
  'arm64-v8a': Architecture.arm64,
  'x86_64': Architecture.x64,
};

Future<void> main(List<String> args) async {
  final scratch = Uri.directory(args[0]);
  final pubspec = File(args[1]).absolute;
  final sourceConfig = File(args[2]).absolute;
  final graph = File(args[3]);
  final dart = File(args[4]).absolute.uri;
  final manifest = File(args[5]);
  final outputRoot = manifest.parent.uri.resolve('libraries/');
  final expected = args[6].split(',').toSet();

  // The runner writes next to the package config. Rebase URIs into the
  // sandbox without staging dependency trees or resolving their symlinks.
  final config = File.fromUri(scratch.resolve('package_config.json'));
  final configJson = jsonDecode(sourceConfig.readAsStringSync()) as Map;
  for (final package in configJson['packages'] as List) {
    package['rootUri'] = sourceConfig.uri
        .resolve(package['rootUri'] as String)
        .toString();
  }
  config.writeAsStringSync(jsonEncode(configJson));
  graph.copySync(scratch.resolve('package_graph.json').toFilePath());

  final runner = NativeAssetsBuildRunner(
    logger: Logger('')
      ..onRecord.listen((record) {
        if (record.level >= Level.WARNING) stderr.writeln(record.message);
      }),
    dartExecutable: dart,
    fileSystem: const LocalFileSystem(),
    packageLayout: PackageLayout.fromPackageConfig(
      const LocalFileSystem(),
      await loadPackageConfigUri(config.uri),
      config.uri,
      (loadYaml(pubspec.readAsStringSync()) as YamlMap)['name'] as String,
      includeDevDependencies: false,
    ),
    userDefines: UserDefines(workspacePubspec: pubspec.uri),
  );
  final entries = <KernelAsset>[];
  final slices = args.skip(7).toList()
    ..sort(
      (a, b) => _architectures[a]!.name.compareTo(_architectures[b]!.name),
    );
  for (final slice in slices) {
    final architecture = _architectures[slice]!;
    final result = await runner.build(
      linkingEnabled: true,
      extensions: [
        CodeAssetExtension(
          targetArchitecture: architecture,
          targetOS: OS.android,
          linkModePreference: LinkModePreference.dynamic,
          android: AndroidCodeConfig(targetNdkApi: 24),
        ),
      ],
    );
    if (result.isFailure) {
      throw StateError(
        'Native build hook failed for $slice: ${result.failure}',
      );
    }
    final build = result.success;
    if (build.encodedAssetsForLinking.isNotEmpty) {
      throw UnsupportedError('Link hook inputs require recorded uses: $slice');
    }
    final byId = SplayTreeMap<String, String>();
    final seen = <String>{};
    for (final encoded in build.encodedAssets) {
      final asset = CodeAsset.fromEncoded(encoded);
      if (asset.linkMode is! DynamicLoadingBundled) {
        throw UnsupportedError(
          'Only bundled code assets are supported: ${asset.id}',
        );
      }
      final uri = asset.file!;
      final soname = uri.pathSegments.last;
      if (!seen.add(soname) ||
          !expected.contains(soname) ||
          byId.containsKey(asset.id)) {
        throw StateError(
          'Duplicate or undeclared native output: $slice/$soname (${asset.id})',
        );
      }
      final out = File.fromUri(outputRoot.resolve('$slice/$soname'));
      out.parent.createSync(recursive: true);
      File.fromUri(uri).copySync(out.path);
      byId[asset.id] = soname;
    }
    final missing = expected.difference(seen);
    if (missing.isNotEmpty)
      throw StateError('Missing native outputs in $slice: $missing');
    for (final mapping in byId.entries) {
      entries.add(
        KernelAsset(
          id: mapping.key,
          target: Target.fromArchitectureAndOS(architecture, OS.android),
          path: KernelAssetAbsolutePath(Uri.file(mapping.value)),
        ),
      );
    }
  }
  manifest.writeAsStringSync(
    jsonEncode(jsonDecode(KernelAssets(entries).toNativeAssetsFile())),
  );
}
