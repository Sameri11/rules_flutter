import 'dart:convert';
import 'dart:io';

import 'package:code_assets/code_assets.dart';
import 'package:file/local.dart';
import 'package:flutter_tools/src/isolated/native_assets/native_assets.dart'
    show FlutterCodeAsset;
import 'package:flutter_tools/src/isolated/native_assets/native_assets_manifest.dart';
import 'package:hooks/hooks.dart';
import 'package:hooks_runner/hooks_runner.dart';
import 'package:logging/logging.dart';
import 'package:package_config/package_config.dart';
import 'package:yaml/yaml.dart';

final class _CodeProtocolExtension extends ProtocolExtension {
  _CodeProtocolExtension(this.delegate, this.config);

  final CodeAssetExtension delegate;
  final Map<String, dynamic> config;

  @override
  void setupLogger(Logger logger) {
    super.setupLogger(logger);
    delegate.setupLogger(logger);
  }

  @override
  void setupLinkInput(LinkInputBuilder input) {
    delegate.setupLinkInput(input);
    final extensions = input.config.json['extensions'] as Map<String, Object?>;
    final code = extensions['code_assets'] as Map<String, Object?>;
    code.addAll(config);
  }

  @override
  Future<ValidationErrors> validateLinkInput(LinkInput input) =>
      delegate.validateLinkInput(input);

  @override
  Future<ValidationErrors> validateLinkOutput(LinkInput input, LinkOutput output) =>
      delegate.validateLinkOutput(input, output);

  @override
  Future<ValidationErrors> validateApplicationAssets(List<EncodedAsset> assets) =>
      delegate.validateApplicationAssets(assets);

  @override
  Iterable<Uri> outputFiles(List<EncodedAsset> assets) => delegate.outputFiles(assets);
}

Future<void> main(List<String> args) async {
  final recipe = jsonDecode(File(args[0]).readAsStringSync()) as Map<String, dynamic>;
  final slices = recipe['slices'] as Map<String, dynamic>;
  final packages = recipe['packages'] as Map<String, dynamic>;
  final output = File(args[1]);
  final linkPackages = jsonDecode(args[6]) as Map<String, dynamic>;
  final linkOutputs = jsonDecode(args[7]) as Map<String, dynamic>;
  final toolchain = jsonDecode(args[8]) as Map<String, dynamic>;
  final release = args[9] == 'true';
  final recordedUses = args[5].isEmpty ? null : File(args[5]).absolute.uri;
  if (release && linkPackages.isNotEmpty && recordedUses == null) {
    throw StateError('Release link hooks require recorded uses');
  }

  final outputTargets = <FlutterCodeAsset, FlutterCodeAssetTargetLocation>{};
  PackageLayout? packageLayout;
  NativeAssetsBuildRunner? runner;
  if (release && linkPackages.isNotEmpty) {
    final packageConfigFile = File(args[2]).absolute;
    final packageConfig = await loadPackageConfigUri(packageConfigFile.uri);
    final pubspec = File(args[3]).absolute;
    final appName = (loadYaml(pubspec.readAsStringSync()) as YamlMap)['name'] as String;
    packageLayout = PackageLayout.fromPackageConfig(
      const LocalFileSystem(),
      packageConfig,
      packageConfigFile.uri,
      appName,
      includeDevDependencies: false,
    );
    runner = NativeAssetsBuildRunner(
      logger: Logger('')
        ..onRecord.listen((record) {
          if (record.level >= Level.WARNING) {
            stderr.writeln('${record.level.name}: ${record.message}${record.error == null ? '' : ' ${record.error}'}');
          }
        }),
      dartExecutable: Uri.file(Platform.resolvedExecutable),
      fileSystem: const LocalFileSystem(),
      packageLayout: packageLayout,
    );
  }

  for (var sliceIndex = 0; sliceIndex < slices.length; sliceIndex++) {
    final slice = slices.entries.elementAt(sliceIndex);
    final config = (slice.value as Map<String, dynamic>)['code_config'] as Map<String, dynamic>;
    final osName = config['target_os'] as String;
    final architectureName = config['target_architecture'] as String;
    final os = OS.values.firstWhere(
      (value) => value.name == osName,
      orElse: () => throw FormatException('Unsupported Target OS $osName in slice ${slice.key}'),
    );
    final architecture = Architecture.values.firstWhere(
      (value) => value.name == architectureName,
      orElse: () => throw FormatException('Unsupported architecture $architectureName in slice ${slice.key}'),
    );
    final encodedAssets = <Map<String, Object?>>[];
    final encodedAssetsForLinking = <String, List<Map<String, Object?>>>{};
    for (final package in packages.entries) {
      final details = package.value as Map<String, dynamic>;
      final assets = (!release && details.containsKey('debug_assets')
          ? details['debug_assets']
          : details['assets']) as List<dynamic>? ?? const [];
      for (final rawAsset in assets) {
        final asset = rawAsset as Map<String, dynamic>;
        final id = asset['id'] as String;
        final prefix = 'package:${package.key}/';
        if (!id.startsWith(prefix)) {
          throw FormatException('Native asset $id does not belong to package ${package.key}');
        }
        if (asset['link_mode'] != 'static' && asset['link_mode'] != 'dynamic_bundled') {
          throw FormatException('Unsupported link mode ${asset['link_mode']} for $id');
        }
        if (asset['link_mode'] == 'static') {
          if (!release) continue;
          final paths = (details['link_inputs'] as Map<String, dynamic>? ?? const {})[slice.key] as List<dynamic>? ?? const [];
          if (paths.isEmpty) {
            throw StateError('Missing link input ${asset['file']} for $id in ${slice.key}');
          }
          final input = File(paths.first as String).absolute;
          final linkTo = details['link_to'] as String? ?? package.key;
          final codeAsset = CodeAsset(
            package: package.key,
            name: id.substring(prefix.length),
            linkMode: StaticLinking(),
            file: input.uri,
          );
          encodedAssetsForLinking.putIfAbsent(linkTo, () => []).add(codeAsset.encode().toJson());
        } else {
          final fileName = asset['file'] as String;
          final codeAsset = CodeAsset(
            package: package.key,
            name: id.substring(prefix.length),
            linkMode: DynamicLoadingBundled(),
            file: Uri(path: fileName),
          );
          encodedAssets.add(codeAsset.encode().toJson());
          outputTargets[FlutterCodeAsset(codeAsset: codeAsset, os: os, architecture: architecture)] =
              FlutterCodeAssetTargetLocation(runtimePath: NativeAssetAbsolutePath(fileName));
        }
      }
    }

    if (release && linkPackages.isNotEmpty) {
      final buildResult = BuildResult.fromJson({
        'encodedAssets': encodedAssets,
        'encodedAssetsForLinking': encodedAssetsForLinking,
        'dependencies': const <String>[],
      });
      final extension = _CodeProtocolExtension(CodeAssetExtension(
        targetArchitecture: architecture,
        targetOS: os,
        linkModePreference: LinkModePreference.dynamic,
        cCompiler: CCompilerConfig(
          compiler: Uri.file('${Directory.current.path}/${toolchain['compiler']}'),
          linker: Uri.file('${Directory.current.path}/${toolchain['linker']}'),
          archiver: Uri.file('${Directory.current.path}/${toolchain['archiver']}'),
        ),
      ), config);
      final linked = await runner!.link(
        extensions: [extension],
        buildResult: buildResult,
        // The replacement requires entry points and compiler data unavailable here.
        // ignore: deprecated_member_use
        resourceIdentifiers: recordedUses,
      );
      if (linked.isFailure) {
        throw StateError('Native link hook failed for ${slice.key}: ${linked.failure}');
      }
      final expected = (linkOutputs[slice.key] as List<dynamic>).cast<Map<String, dynamic>>();
      final expectedById = {for (final item in expected) item['id'] as String: item};
      for (final encoded in linked.success.encodedAssets) {
        final asset = CodeAsset.fromEncoded(encoded);
        final descriptor = expectedById.remove(asset.id);
        if (descriptor == null) {
          throw StateError('Unexpected link output ${asset.id} (${asset.file?.pathSegments.last}) in ${slice.key}');
        }
        if (asset.linkMode is! DynamicLoadingBundled || asset.file == null) {
          throw StateError('Unsupported link output for ${asset.id}: ${asset.linkMode}');
        }
        final expectedFile = descriptor['file'] as String;
        final actualFile = asset.file!.pathSegments.last;
        if (actualFile != expectedFile) {
          throw StateError('Link output ${asset.id} has file $actualFile; expected $expectedFile');
        }
        final declared = File(descriptor['path'] as String);
        declared.parent.createSync(recursive: true);
        File.fromUri(asset.file!).copySync(declared.path);
        outputTargets[FlutterCodeAsset(codeAsset: asset, os: os, architecture: architecture)] =
            FlutterCodeAssetTargetLocation(runtimePath: NativeAssetAbsolutePath(expectedFile));
      }
      if (expectedById.isNotEmpty) {
        final missing = expectedById.entries.first;
        throw StateError('Missing link output ${missing.key} (${missing.value['file']}) in ${slice.key}');
      }
    }
  }

  output.writeAsStringSync(
    jsonEncode(NativeAssetsManifest.fromTargetLocations(outputTargets).toJson()),
  );
}
