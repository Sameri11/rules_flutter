import 'dart:collection';
import 'dart:convert';
import 'dart:io';

import 'package:code_assets/code_assets.dart';
import 'package:file/local.dart';
import 'package:hooks_runner/hooks_runner.dart';
import 'package:logging/logging.dart';
import 'package:native_toolchain_c/native_toolchain_c.dart';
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
  final expected = (jsonDecode(args[6]) as Map<String, dynamic>).cast<String, String>();
  final hookFiles = jsonDecode(args[7]) as Map<String, dynamic>;
  final hookVersions = jsonDecode(args[8]) as Map<String, dynamic>;
  final sourceFile = args[9];
  final targetNdkApi = int.parse(args[10]);
  final recordings = args[11].isEmpty ? null : File(args[11]).absolute.uri;
  final linkPackages = jsonDecode(args[12]) as Map<String, dynamic>;
  final release = args[13] == 'release';
  if (release && linkPackages.isNotEmpty && recordings == null) {
    throw StateError('Link hook package ${linkPackages.keys.first} requires recorded uses');
  }
  final appDocument = loadYaml(pubspec.readAsStringSync()) as YamlMap;
  final hooks = appDocument['hooks'];
  final userDefines = hooks is YamlMap ? hooks['user_defines'] : null;
  if (userDefines is YamlMap && userDefines.containsKey('sqlite3')) {
    throw StateError('app pubspec already sets hooks.user_defines.sqlite3');
  }
  if (hooks != null) {
    throw UnsupportedError('app pubspec already has a hooks section; merge hooks.user_defines.sqlite3 explicitly');
  }
  // The runner writes next to the package config. Rebase URIs into the
  // sandbox without staging dependency trees or resolving their symlinks.
  final config = File.fromUri(scratch.resolve('package_config.json'));
  final configJson = jsonDecode(sourceConfig.readAsStringSync()) as Map;
  final configBase = Directory('${pubspec.parent.path}/.dart_tool').absolute.uri;
  for (final package in configJson['packages'] as List) {
    package['rootUri'] = configBase
        .resolve(package['rootUri'] as String)
        .toString();
  }
  config.writeAsStringSync(jsonEncode(configJson));
  final packageGraph = jsonDecode(graph.readAsStringSync()) as Map;
  final sqliteRow = (packageGraph['packages'] as List).cast<Map>().firstWhere((row) => row['name'] == 'sqlite3');
  final lockVersion = sqliteRow['version'];
  if (hookVersions['sqlite3'] != lockVersion) {
    throw FormatException('hook package sqlite3 recipe version ${hookVersions['sqlite3']} does not match lock version $lockVersion for Target OS android');
  }
  graph.copySync(scratch.resolve('package_graph.json').toFilePath());

  final packageLayout = PackageLayout.fromPackageConfig(
    const LocalFileSystem(),
    await loadPackageConfigUri(config.uri),
    config.uri,
    (loadYaml(pubspec.readAsStringSync()) as YamlMap)['name'] as String,
    includeDevDependencies: false,
  );
  final compiler = CCompilerConfig(
    compiler: Uri.file(Platform.environment['FLUTTER_HOOK_CC']!),
    linker: Uri.file(Platform.environment['FLUTTER_HOOK_LD']!),
    archiver: Uri.file(Platform.environment['FLUTTER_HOOK_AR']!),
  );
  final entries = <KernelAsset>[];
  final slices = args.skip(14).toList()
    ..sort(
      (a, b) => _architectures[a]!.name.compareTo(_architectures[b]!.name),
    );
  for (final slice in slices) {
    final architecture = _architectures[slice]!;
    final hookDirectory = Directory.fromUri(scratch.resolve('hook_inputs/$slice/'))..createSync(recursive: true);
    for (final entry in (hookFiles[slice] as Map<String, dynamic>).entries) {
      File(entry.key).copySync('${hookDirectory.path}/${entry.value}');
    }
    final stagedPubspec = File.fromUri(scratch.resolve('pubspec_$slice.yaml'))
      ..writeAsStringSync(
        sourceFile.isEmpty
            ? '${pubspec.readAsStringSync()}\nhooks:\n  user_defines:\n    sqlite3:\n      source: test-sqlite3\n      directory: ${hookDirectory.path}\n'
            : '${pubspec.readAsStringSync()}\nhooks:\n  user_defines:\n    sqlite3:\n      source: source\n      path: ${File(sourceFile).absolute.path}\n',
      );
    final runner = NativeAssetsBuildRunner(
      logger: Logger('')
        ..onRecord.listen((record) {
          if (record.level >= Level.WARNING) {
            stderr.writeln('${record.level.name}: ${record.message}${record.error == null ? '' : ' ${record.error}'}');
          }
        }),
      dartExecutable: dart,
      fileSystem: const LocalFileSystem(),
      packageLayout: packageLayout,
      userDefines: UserDefines(workspacePubspec: stagedPubspec.uri),
    );
    final extensions = [
      CodeAssetExtension(
        targetArchitecture: architecture,
        targetOS: OS.android,
        linkModePreference: LinkModePreference.dynamic,
        cCompiler: compiler,
        android: AndroidCodeConfig(targetNdkApi: targetNdkApi),
      ),
    ];
    final result = await runner.build(
      linkingEnabled: release,
      extensions: extensions,
    );
    if (result.isFailure) {
      throw StateError(
        'Native build hook failed for $slice: ${result.failure}',
      );
    }
    final build = result.success;
    if (recordings == null && build.encodedAssetsForLinking.isNotEmpty) {
      throw UnsupportedError('Link hook inputs require recorded uses: $slice');
    }
    final assets = [...build.encodedAssets];
    if (release && recordings != null) {
      final linked = await runner.link(
        extensions: extensions,
        buildResult: build,
        // ignore: deprecated_member_use
        resourceIdentifiers: recordings,
      );
      if (linked.isFailure) {
        throw StateError('Native link hook failed for $slice: ${linked.failure}');
      }
      assets.addAll(linked.success.encodedAssets);
    }
    final byId = SplayTreeMap<String, String>();
    final seen = <String>{};
    for (final encoded in assets) {
      final asset = CodeAsset.fromEncoded(encoded);
      if (asset.linkMode is! DynamicLoadingBundled) {
        throw UnsupportedError(
          'Only bundled code assets are supported: ${asset.id}',
        );
      }
      final uri = asset.file!;
      final soname = uri.pathSegments.last;
      final declaredName = expected[asset.id];
      if (declaredName == null || declaredName != soname) {
        throw StateError('Unexpected native asset ${asset.id} ($soname) for package ${asset.id.split('/').first}; expected ${declaredName ?? 'no asset'}');
      }
      if (!seen.add(soname) || byId.containsKey(asset.id)) {
        throw StateError('Duplicate native asset ${asset.id} for $slice');
      }
      final out = File.fromUri(outputRoot.resolve('$slice/$soname'));
      out.parent.createSync(recursive: true);
      File.fromUri(uri).copySync(out.path);
      byId[asset.id] = soname;
    }
    final missing = expected.keys.toSet().difference(byId.keys.toSet());
    if (missing.isNotEmpty) {
      final asset = missing.first;
      throw StateError('Missing native asset $asset for package ${asset.split('/').first} in $slice');
    }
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
