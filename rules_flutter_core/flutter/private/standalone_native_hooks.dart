import 'dart:convert';
import 'dart:io';

import 'package:code_assets/code_assets.dart';
import 'package:flutter_tools/src/isolated/native_assets/native_assets.dart'
    show FlutterCodeAsset;
import 'package:flutter_tools/src/isolated/native_assets/native_assets_manifest.dart';

Future<void> main(List<String> args) async {
  final recipe = jsonDecode(File(args[0]).readAsStringSync()) as Map<String, dynamic>;
  final targetLocations = <FlutterCodeAsset, FlutterCodeAssetTargetLocation>{};
  final slices = recipe['slices'] as Map<String, dynamic>;
  final packages = recipe['packages'] as Map<String, dynamic>;
  for (final slice in slices.entries) {
    final config = (slice.value as Map<String, dynamic>)['code_config'] as Map<String, dynamic>;
    final osName = config['os'] as String;
    final architectureName = config['architecture'] as String;
    final os = OS.values.firstWhere(
      (value) => value.name == osName,
      orElse: () => throw FormatException('Unsupported Target OS $osName in slice ${slice.key}'),
    );
    final architecture = Architecture.values.firstWhere(
      (value) => value.name == architectureName,
      orElse: () => throw FormatException('Unsupported architecture $architectureName in slice ${slice.key}'),
    );
    for (final package in packages.entries) {
      final details = package.value as Map<String, dynamic>;
      for (final rawAsset in (details['assets'] as List<dynamic>? ?? const [])) {
        final asset = rawAsset as Map<String, dynamic>;
        final id = asset['id'] as String;
        final prefix = 'package:${package.key}/';
        if (!id.startsWith(prefix)) {
          throw FormatException('Native asset $id does not belong to package ${package.key}');
        }
        final fileName = asset['file'] as String;
        final mode = switch (asset['link_mode'] as String) {
          'dynamic_bundled' => DynamicLoadingBundled(),
          'static' => StaticLinking(),
          final other => throw FormatException('Unsupported link mode $other for $id'),
        };
        final codeAsset = CodeAsset(
          package: package.key,
          name: id.substring(prefix.length),
          linkMode: mode,
          file: Uri(path: fileName),
        );
        targetLocations[FlutterCodeAsset(codeAsset: codeAsset, os: os, architecture: architecture)] =
            FlutterCodeAssetTargetLocation(runtimePath: NativeAssetAbsolutePath(fileName));
      }
    }
  }
  File(args[1]).writeAsStringSync(
    jsonEncode(NativeAssetsManifest.fromTargetLocations(targetLocations).toJson()),
  );
}
