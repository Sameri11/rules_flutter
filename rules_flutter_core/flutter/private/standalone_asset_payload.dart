import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:path/path.dart' as p;
import 'package:yaml/yaml.dart';

final _licenseSeparator = '\n${List<String>.filled(80, '-').join()}\n';
const _zlibDictionary = 'copyrightsoftwaretothisinandorofthe';
final _scaleDirectory = RegExp(r'/?(\d+(\.\d*)?)x$');
const _rejectedFeatures = {
  'flavors': 'flavors:',
  'default-flavor': 'default-flavor:',
  'deferred-components': 'deferred-components:',
  'transformers': 'transformers:',
  'asset:flavors': 'flavor-conditional assets',
  'asset:transformers': 'asset transformers',
};

class _Package {
  const _Package(this.root, this.packageUri);
  final Uri root;
  final Uri packageUri;
}

/// An asset as Flutter resolves it: `entryUri.path` is the encoded bundle key.
class _Asset {
  const _Asset(this.baseDir, this.entryUri, this.relativeUri);
  final String baseDir;
  final Uri entryUri;
  final Uri relativeUri;

  String get file => p.join(baseDir, p.fromUri(relativeUri));

  /// `packages/<name>/` for assets keyed outside their base directory.
  Uri? get prefix {
    if (entryUri == relativeUri) return null;
    final index = entryUri.path.indexOf(relativeUri.path);
    return index == -1 ? null : Uri(path: entryUri.path.substring(0, index));
  }
}

Map<String, dynamic> _map(Object? value, String context) {
  if (value is! Map) throw FormatException('$context must be a map');
  return {for (final entry in value.entries) entry.key.toString(): entry.value};
}

Object? _readYaml(File file) => loadYaml(file.readAsStringSync());

Map<String, dynamic> _readJson(File file) =>
    _map(jsonDecode(file.readAsStringSync()), file.path);

List<Object?> _list(Object? value, String context) {
  if (value is! List) throw FormatException('$context must be a list');
  return value;
}

Map<String, dynamic> _mapValue(Object? value, String context) => _map(value, context);

String _requiredString(Object? value, String context) =>
    value is String && value.isNotEmpty
        ? value
        : (throw FormatException('$context must be a non-empty string'));

/// Parses a pubspec asset path as Flutter does, keeping its percent-encoded form.
Uri _parseAssetUri(String path, File pubspec) {
  final Uri uri;
  try {
    uri = Uri.parse(path);
  } on FormatException catch (error) {
    throw FormatException('${pubspec.path}: invalid asset path $path: ${error.message}');
  }
  return _checkAssetUri(uri, pubspec);
}

Uri _checkAssetUri(Uri uri, File pubspec) {
  if (uri.hasScheme || uri.hasAuthority) throw FormatException('${pubspec.path}: invalid asset path $uri');
  final file = p.normalize(p.fromUri(uri));
  if (p.isAbsolute(file) || p.split(file).first == '..') {
    throw FormatException('${pubspec.path}: invalid asset path $uri');
  }
  return uri;
}

List<String> _validate(Object? manifest) {
  if (manifest == null) return [];
  if (manifest is! Map) return ['Expected YAML map'];
  final errors = <String>[];
  for (final kvp in manifest.entries) {
    if (kvp.key is! String) {
      errors.add('Expected YAML key to be a string, but got ${kvp.key}.');
      continue;
    }
    if (kvp.key == 'name' && kvp.value is! String) {
      errors.add('Expected "${kvp.key}" to be a string, but got ${kvp.value}.');
    } else if (kvp.key == 'flutter' && kvp.value != null) {
      final flutter = kvp.value;
      if (flutter is Map) {
        _validateFlutter(flutter, errors);
      } else {
        errors.add('Expected "${kvp.key}" section to be an object or null, but got $flutter.');
      }
    }
  }
  return errors;
}

void _validateFlutter(Map<Object?, Object?> yaml, List<String> errors) {
  for (final kvp in yaml.entries) {
    final yamlKey = kvp.key;
    final yamlValue = kvp.value;
    if (yamlKey is! String) {
      errors.add('Expected YAML key to be a string, but got $yamlKey (${yamlValue.runtimeType}).');
      continue;
    }
    switch (yamlKey) {
      case 'uses-material-design':
        if (yamlValue is! bool) {
          errors.add('Expected "$yamlKey" to be a bool, but got $yamlValue (${yamlValue.runtimeType}).');
        }
      case 'assets' || 'shaders':
        errors.addAll(_assetErrors(yamlValue));
      case 'fonts':
        if (yamlValue is! List) {
          errors.add('Expected "$yamlKey" to be a list, but got $yamlValue (${yamlValue.runtimeType}).');
        } else if (yamlValue.isNotEmpty && yamlValue.first is! Map) {
          errors.add(
            'Expected "$yamlKey" to contain maps, but the first element is $yamlValue (${yamlValue.runtimeType}).',
          );
        } else {
          _validateFonts(yamlValue, errors);
        }
      case 'licenses':
        if (yamlValue is! List) {
          errors.add('Expected "$yamlKey" to be a list of files, but got $yamlValue (${yamlValue.runtimeType}).');
        } else {
          for (var i = 0; i < yamlValue.length; i++) {
            if (yamlValue[i] is! String) {
              errors.add(
                'Expected "$yamlKey" to be a list of files, but element at index $i was a ${yamlValue[i].runtimeType}.',
              );
            }
          }
        }
      case 'module':
        if (yamlValue is! Map) {
          errors.add('Expected "$yamlKey" to be an object, but got $yamlValue (${yamlValue.runtimeType}).');
        } else {
          if (yamlValue['androidX'] != null && yamlValue['androidX'] is! bool) {
            errors.add('The "androidX" value must be a bool if set.');
          }
          if (yamlValue['androidPackage'] != null && yamlValue['androidPackage'] is! String) {
            errors.add('The "androidPackage" value must be a string if set.');
          }
          if (yamlValue['iosBundleIdentifier'] != null && yamlValue['iosBundleIdentifier'] is! String) {
            errors.add('The "iosBundleIdentifier" section must be a string if set.');
          }
        }
      case 'plugin':
        if (yamlValue is! Map) {
          errors.add('Expected "$yamlKey" to be an object, but got $yamlValue (${yamlValue.runtimeType}).');
        }
      case 'generate' || 'config':
        break;
      case 'disable-swift-package-manager':
        errors.add(
          'The "disable-swift-package-manager" configuration has moved. In your pubspec.yaml:\n'
          '# Before\n'
          'flutter:\n'
          '  disable-swift-package-manager: true\n'
          '\n'
          '# After\n'
          'flutter:\n'
          '  config:\n'
          '    enable-swift-package-manager: false\n',
        );
      default:
        errors.add('Unexpected child "$yamlKey" found under "flutter".');
    }
  }
}

List<String> _assetErrors(Object? yaml) {
  if (yaml == null) return [];
  if (yaml is! List) return ['Expected "assets" to be a list, but got $yaml (${yaml.runtimeType}).'];
  final errors = <String>[];
  for (final entry in yaml) {
    if (entry == null || entry == '') {
      errors.add('Asset manifest contains a null or empty uri.');
    } else if (entry is String) {
      if (Uri.tryParse(entry) == null) errors.add('Asset manifest contains invalid uri: $entry.');
    } else if (entry is Map) {
      final path = entry['path'];
      if (entry.isNotEmpty && path is! String) {
        errors.add(
          'Asset manifest entry is malformed. '
          'Expected asset entry to be either a string or a map '
          'containing a "path" entry. Got ${path.runtimeType} instead.',
        );
      }
      if (path is String && entry['platforms'] != null) {
        final platforms = entry['platforms'];
        final platformErrors = <String>[];
        if (platforms is! List) {
          platformErrors.add('Expected platforms to be a list of String, but got $platforms (${platforms.runtimeType}).');
        } else {
          for (var i = 0; i < platforms.length; i++) {
            if (platforms[i] is! String) {
              platformErrors.add('Expected platforms to be a list of String, but element at index $i was a ${platforms[i].runtimeType}.');
            }
          }
          if (platformErrors.isEmpty) {
            const valid = {'android', 'ios', 'web', 'windows', 'linux', 'macos'};
            final invalid = platforms.cast<String>().toSet().difference(valid);
            if (invalid.isNotEmpty) {
              platformErrors.add('Invalid platform(s): "${invalid.join(", ")}". Supported platforms are: "${valid.join(", ")}".');
            }
          }
        }
        if (platformErrors.isNotEmpty) {
          errors.add('Unable to parse assets section.\n${platformErrors.map((error) => 'In platforms section of asset "$path": $error').join('\n')}');
        }
      }
    } else {
      errors.add('Assets entry had unexpected shape. Expected a string or an object. Got ${entry.runtimeType} instead.');
    }
  }
  return errors;
}

void _validateFonts(List<Object?> fonts, List<String> errors) {
  const fontWeights = {100, 200, 300, 400, 500, 600, 700, 800, 900};
  for (final fontMap in fonts) {
    if (fontMap is! Map) {
      errors.add('Unexpected child "$fontMap" found under "fonts". Expected a map.');
      continue;
    }
    for (final key in fontMap.keys.where((key) => key != 'family' && key != 'fonts')) {
      errors.add('Unexpected child "$key" found under "fonts".');
    }
    if (fontMap['family'] != null && fontMap['family'] is! String) {
      errors.add('Font family must either be null or a String.');
    }
    final fontList = fontMap['fonts'];
    if (fontList == null) continue;
    if (fontList is! List) {
      errors.add('Expected "fonts" to either be null or a list.');
      continue;
    }
    for (final font in fontList) {
      if (font is! Map) {
        errors.add('Expected "fonts" to be a list of maps.');
        continue;
      }
      for (final kvp in font.entries) {
        final fontKey = kvp.key;
        if (fontKey is! String) errors.add('Expected "$fontKey" under "fonts" to be a string.');
        switch (fontKey) {
          case 'asset':
            if (kvp.value is! String) {
              errors.add('Expected font asset ${kvp.value} ((${kvp.value.runtimeType})) to be a string.');
            }
          case 'weight':
            if (!fontWeights.contains(kvp.value)) {
              errors.add('Invalid value ${kvp.value} ((${kvp.value.runtimeType})) for font -> weight.');
            }
          case 'style':
            if (kvp.value != 'normal' && kvp.value != 'italic') {
              errors.add('Invalid value ${kvp.value} ((${kvp.value.runtimeType})) for font -> style.');
            }
          default:
            errors.add('Unexpected key $fontKey ((${kvp.value.runtimeType})) under font.');
        }
      }
    }
  }
}

typedef _FontFamily = (String, List<(String, Object?, Object?)>);

List<_FontFamily> _fontFamilies(Map<String, dynamic> flutter) {
  final families = <_FontFamily>[];
  for (final family in (flutter['fonts'] as List?) ?? const []) {
    if (family is! Map) continue;
    final name = family['family'] as String?;
    final files = family['fonts'] as List?;
    if (name == null) {
      stderr.writeln('Warning: Missing family name for font.');
      continue;
    }
    if (files == null) {
      stderr.writeln('Warning: No fonts specified for font $name');
      continue;
    }
    final fonts = <(String, Object?, Object?)>[];
    for (final file in files.cast<Map>()) {
      final asset = file['asset'] as String?;
      if (asset == null) {
        stderr.writeln('Warning: Missing asset in fonts for $name');
        continue;
      }
      fonts.add((asset, file['weight'], file['style']));
    }
    if (fonts.isNotEmpty) families.add((name, fonts));
  }
  return families;
}

class _Inputs {
  _Inputs(Iterable<String> paths) {
    for (final path in paths) {
      var current = _key(path);
      files.add(current);
      var parent = p.dirname(current);
      while (parent != current && directories.add(parent)) {
        current = parent;
        parent = p.dirname(current);
      }
    }
  }

  final files = <String>{};
  final directories = <String>{};

  static String _key(String path) => p.normalize(p.absolute(path));

  bool isFile(String path) => files.contains(_key(path));

  bool isDirectory(String path) => directories.contains(_key(path));

  Iterable<String> filesIn(String directory) =>
      Directory(directory).listSync().whereType<File>().map((file) => file.path).where(isFile);

  Iterable<String> directoriesIn(String directory) =>
      Directory(directory).listSync().whereType<Directory>().map((entry) => entry.path).where(isDirectory);
}

class _Bundle {
  _Bundle(this.options, this.shaders, this.inputs);
  final Map<String, String> options;
  final List<String> shaders;
  final _Inputs inputs;
  final Map<String, _Package> packages = {};
  final Map<String, List<String>> assets = {};
  final Map<String, List<String>> packageLicenses = {};
  final List<Map<String, Object?>> fonts = [];
  final Set<String> written = {};
  final List<(_Asset, String, File)> declaredShaders = [];
  final Set<String> assetFiles = {};
  final List<(File, String)> pendingCopies = [];
  late final Directory output = Directory(options['out']!)..createSync(recursive: true);

  Future<void> build() async {
    final timer = Stopwatch()..start();
    final timing = <String>[];
    var previous = Duration.zero;
    void phase(String name) {
      final elapsed = timer.elapsed;
      timing.add('PAYLOAD_PHASE $name ${elapsed.inMilliseconds - previous.inMilliseconds}');
      previous = elapsed;
    }

    final appPubspec = File(options['app-pubspec']!);
    final appDocument = _readYaml(appPubspec);
    final appName = _requiredString(appDocument is Map ? appDocument['name'] : null, '${appPubspec.path}: name');
    final config = _readJson(File(options['package-config']!));
    final configBase = Directory(options['package-config-base']!).absolute.uri;
    for (final row in _list(config['packages'], 'package-config packages')) {
      final packageRow = _mapValue(row, 'package-config entry');
      final name = _requiredString(packageRow['name'], 'package-config name');
      final root = configBase.resolve(_requiredString(packageRow['rootUri'], 'rootUri for $name'));
      final packageUri = _requiredString(packageRow['packageUri'], 'packageUri for $name');
      final base = root.path.endsWith('/') ? root : root.replace(path: '${root.path}/');
      packages[name] = _Package(base, base.resolve(packageUri));
    }
    final graph = _readJson(File(options['package-graph']!));
    final included = _dependencyClosure(appName, graph);
    final documents = {
      for (final name in included) name: name == appName ? appDocument : _readYaml(_pubspec(name)),
    };
    _checkEligibility(
      documents,
      appName,
      appPubspec,
      _mapValue(jsonDecode(options['hook-packages']!), 'hook package versions'),
      _hookOutputs(),
    );
    phase('read');
    final appErrors = _validate(appDocument);
    if (appErrors.isNotEmpty) {
      throw FormatException('${appPubspec.path}: Error detected in pubspec.yaml:\n${appErrors.join('\n')}');
    }
    final appFlutter = _flutter(appDocument);
    final appFonts = _fontFamilies(appFlutter);
    _readAssets(appPubspec, appFlutter, appFonts, null);
    final usesMaterialDesign = appFlutter['uses-material-design'] == true;
    if (usesMaterialDesign) {
      fonts.add({'family': 'MaterialIcons', 'fonts': [{'asset': 'fonts/MaterialIcons-Regular.otf'}]});
    }
    fonts.addAll(_fonts(appFonts, appPubspec, null));

    for (final name in included) {
      if (name == appName) {
        _collectPackageLicenses(appPubspec, appFlutter, appName, appPubspec.absolute.parent.uri, isApp: true);
        continue;
      }
      final pubspec = _pubspec(name);
      final document = documents[name];
      final errors = _validate(document);
      if (errors.isNotEmpty) {
        stderr.writeln('${pubspec.path}: Error detected in pubspec.yaml:\n${errors.join('\n')}');
        continue;
      }
      final flutter = _flutter(document);
      final packageFonts = _fontFamilies(flutter);
      _collectPackageLicenses(pubspec, flutter, name, packages[name]!.root, isApp: false);
      _readAssets(pubspec, flutter, packageFonts, name);
      fonts.addAll(_fonts(packageFonts, pubspec, name));
    }
    for (final (asset, key, pubspec) in declaredShaders) {
      if (assetFiles.contains(p.normalize(p.absolute(asset.file)))) {
        throw FormatException('${pubspec.path}: shader $key is also declared as an asset');
      }
    }
    phase('collect');
    var nextShader = 0;
    Future<void> worker() async {
      while (nextShader < declaredShaders.length) {
        final (asset, key, pubspec) = declaredShaders[nextShader++];
        final target = File(p.joinAll([output.path, ...key.split('/')]));
        target.parent.createSync(recursive: true);
        final flags = options['shader-args']!.split('\n').where((s) => s.isNotEmpty).toList();
        Future<ProcessResult> compile(List<String> targets) => Process.run(options['impellerc']!, [
          ...targets, '--iplr', '--sl=${target.path}', '--spirv=${target.path}.spirv',
          '--input=${asset.file}', '--input-type=frag', '--include=${p.dirname(asset.file)}',
          '--include=${options['shader-lib']}',
        ]);
        var result = await compile(flags);
        if (result.exitCode != 0 && flags.length > 1 && flags.contains('--sksl')) {
          final first = result;
          result = await compile(flags.where((flag) => flag != '--sksl').toList());
          if (result.exitCode == 0) {
            stderr.writeln('warning: Shader `${asset.file}` is incompatible with SkSL. This shader will not load when running with the Skia backend.');
            stderr.writeln('impellerc failure: ${first.stderr}');
          }
        }
        if (result.exitCode != 0) throw FormatException('${pubspec.path}: shader $key: impellerc failure: exit code ${result.exitCode}: ${result.stderr}');
        final spirv = File('${target.path}.spirv');
        if (spirv.existsSync()) spirv.deleteSync();
      }
    }
    await Future.wait(List.generate(
      declaredShaders.length < Platform.numberOfProcessors ? declaredShaders.length : Platform.numberOfProcessors,
      (_) => worker(),
    ));
    phase('shaders');
    if (usesMaterialDesign) {
      _copy(File(options['material-font']!), 'fonts/MaterialIcons-Regular.otf');
    }
    for (final shader in shaders) {
      _copy(File(shader), 'shaders/${p.basename(shader)}');
    }
    for (final (source, encodedPath) in pendingCopies) {
      final target = File(p.joinAll([output.path, ...encodedPath.split('/')]));
      target.parent.createSync(recursive: true);
      source.copySync(target.path);
    }
    final assetBytes = pendingCopies.fold<int>(0, (total, copy) => total + copy.$1.lengthSync());
    timing.add('PAYLOAD_SHADERS ${declaredShaders.length}');
    timing.add('PAYLOAD_ASSET_FILES ${pendingCopies.length}');
    timing.add('PAYLOAD_ASSET_BYTES $assetBytes');
    phase('copy');
    final binary = _encodeMessageCodec(_binaryManifest());
    File(p.join(output.path, 'AssetManifest.bin')).writeAsBytesSync(binary);
    File(p.join(output.path, 'FontManifest.json')).writeAsStringSync(jsonEncode(fonts));
    phase('manifests');
    final notices = _notices();
    final compressed = ZLibEncoder(dictionary: utf8.encode(_zlibDictionary), gzip: true, level: 9).convert(utf8.encode(notices));
    File(p.join(output.path, 'NOTICES.Z')).writeAsBytesSync(compressed);
    phase('notices');
    if (options['test-bundle'] != 'true') {
      final nativeManifest = options['native-assets-manifest'];
      if (nativeManifest == null) {
        File(p.join(output.path, 'NativeAssetsManifest.json')).writeAsStringSync('{"format-version":[1,0,0],"native-assets":{}}');
      } else {
        File(nativeManifest).copySync(p.join(output.path, 'NativeAssetsManifest.json'));
      }
    }
    phase('native_assets');
    timing.add('PAYLOAD_TOTAL ${timer.elapsed.inMilliseconds}');
    stderr.write('${timing.join('\n')}\n');
    File(options['timing-output']!).writeAsStringSync('${timing.join('\n')}\n');
  }

  File _pubspec(String name) {
    final package = packages[name];
    if (package == null || package.root.scheme != 'file') {
      throw FormatException('package_config.json has no file package named $name');
    }
    final pubspec = File(p.join(Directory.fromUri(package.root).path, 'pubspec.yaml'));
    if (!inputs.isFile(pubspec.path)) {
      final workspacePath = p.relative(pubspec.path);
      throw FormatException(
        'package $name is missing its declared pubspec.yaml input at $workspacePath; '
        'add pubspec.yaml to the filegroup passed in path_deps',
      );
    }
    return pubspec;
  }

  List<String> _dependencyClosure(String rootName, Map<String, dynamic> graph) {
    final rows = _list(graph['packages'], 'package graph packages');
    final dependencies = <String, List<String>>{};
    final devDependencies = <String, List<String>>{};
    for (final row in rows) {
      final value = _mapValue(row, 'package graph entry');
      final name = _requiredString(value['name'], 'package graph package name');
      dependencies[name] = _strings(value['dependencies']);
      devDependencies[name] = _strings(value['devDependencies']);
    }
    if (!dependencies.containsKey(rootName)) throw FormatException('package_graph missing $rootName');
    final order = <String>{rootName};
    final pending = <String>[
      ...dependencies[rootName]!,
      ...devDependencies[rootName]!,
    ];
    while (pending.isNotEmpty) {
      final name = pending.removeLast();
      if (!order.add(name)) continue;
      final children = dependencies[name];
      if (children == null) throw FormatException('package_graph missing $name');
      pending.addAll(children);
    }
    final reachable = <String>{};
    pending.add(rootName);
    if (options['test-bundle'] == 'true') {
      pending.addAll(devDependencies[rootName]!);
    }
    while (pending.isNotEmpty) {
      final name = pending.removeLast();
      if (!reachable.add(name)) continue;
      pending.addAll(dependencies[name]!);
    }
    return order.where(reachable.contains).toList();
  }

  void _collectPackageLicenses(
    File pubspec,
    Map<String, dynamic> flutter,
    String package,
    Uri root, {
    required bool isApp,
  }) {
    final licenses = flutter['licenses'] as List?;
    if (licenses == null) return;
    final rootPath = p.normalize(p.fromUri(root));
    packageLicenses[package] = [
      for (final item in licenses) _licensePath(pubspec, package, root, rootPath, item as String, isApp),
    ];
  }

  String _licensePath(File pubspec, String package, Uri root, String rootPath, String relative, bool isApp) {
    final path = p.normalize(p.fromUri(root.resolve(relative)));
    if (!isApp && path != rootPath && !p.isWithin(rootPath, path)) {
      throw FormatException(
        '${pubspec.path}: package "$package" specified a license path "$relative" that escapes its package directory',
      );
    }
    if (!inputs.isFile(path)) {
      throw FormatException(
        '${pubspec.path}: package $package specified an additional license at $path, but this file does not exist',
      );
    }
    return path;
  }

  void _checkEligibility(
    Map<String, Object?> documents,
    String appName,
    File appPubspec,
    Map<String, dynamic> hookPackages,
    Map<String, dynamic> recipeVersions,
  ) {
    for (final entry in documents.entries) {
      final document = entry.value;
      final flutter = document is Map ? document['flutter'] : null;
      if (flutter is! Map) continue;
      final pubspec = entry.key == appName ? appPubspec : _pubspec(entry.key);
      for (final feature in _rejectedFeatures.entries) {
        if (flutter.containsKey(feature.key)) {
          throw FormatException('${pubspec.path}: ${feature.value} is not supported by standalone assets');
        }
      }
      for (final section in ['assets', 'shaders']) {
        final entries = flutter[section];
        if (entries is! List) continue;
        for (final asset in entries) {
          if (asset is! Map) continue;
          for (final key in asset.keys) {
            if (key == 'path' || key == 'platforms') continue;
            final feature = _rejectedFeatures['asset:$key'] ?? 'asset option $key';
            throw FormatException(
              '${pubspec.path}: $feature are not supported by standalone assets',
            );
          }
        }
      }
    }
    if (options['test-bundle'] != 'true') {
      for (final entry in hookPackages.entries) {
        final recipeVersion = recipeVersions[entry.key];
        if (recipeVersion == null) {
          throw FormatException('hook package ${entry.key} has no recipe for Target OS ${options['target-os']}');
        }
        if (entry.value != recipeVersion) {
          throw FormatException('hook package ${entry.key} recipe version $recipeVersion does not match lock version ${entry.value} for Target OS ${options['target-os']}');
        }
      }
    }
  }

  /// Reads recipe versions from the platform manifest.
  Map<String, dynamic> _hookOutputs() {
    final path = options['hook-outputs-manifest'];
    if (path == null) return {};
    final manifest = _readJson(File(path));
    final packages = _mapValue(manifest['packages'], '$path: packages');
    return {
      for (final entry in packages.entries)
        entry.key: _mapValue(entry.value, '$path: ${entry.key}')['version'],
    };
  }

  Map<String, dynamic> _flutter(Object? document) {
    final value = document is Map ? document['flutter'] : null;
    return value == null ? {} : _map(value, 'flutter');
  }

  void _readAssets(File pubspec, Map<String, dynamic> flutter, List<_FontFamily> families, String? packageName) {
    final assetEntries = (flutter['assets'] as List?) ?? const [];
    final shaderEntries = (flutter['shaders'] as List?) ?? const [];
    Uri entryUri(Object entry) => _checkAssetUri(
      entry is String ? Uri.parse(entry) : Uri(pathSegments: ((entry as Map)['path'] as String).split('/')),
      pubspec,
    );
    for (final shader in shaderEntries) {
      if (shader is Map && shader.isEmpty) continue;
      final shaderPath = entryUri(shader).path;
      for (final asset in assetEntries) {
        if (asset is Map && asset.isEmpty) continue;
        final assetPath = entryUri(asset).path;
        if (assetPath == shaderPath) {
          throw FormatException('${pubspec.path}: Error: Shader "$shaderPath" is also defined as an asset. Shaders should only be defined in the "shaders" section of the pubspec.yaml, not in the "assets" section.');
        }
        if (assetPath.endsWith('/') && shaderPath.startsWith(assetPath)) {
          throw FormatException('${pubspec.path}: Error: Shader "$shaderPath" is included in the asset directory "$assetPath". Shaders should only be defined in the "shaders" section of the pubspec.yaml, not in the "assets" section.');
        }
      }
    }
    for (final entry in assetEntries) {
      if (entry is Map && entry.isEmpty) continue;
      final uri = entryUri(entry);
      if (!_matchesPlatform(entry)) continue;
      if (uri.path.endsWith('/')) {
        _addDirectory(pubspec, uri, packageName);
      } else {
        _addAsset(pubspec, _resolveAsset(pubspec, uri, packageName));
      }
    }
    for (final entry in shaderEntries) {
      if (entry is Map && entry.isEmpty) continue;
      final uri = entryUri(entry);
      if (!_matchesPlatform(entry)) continue;
      final asset = _resolveAsset(pubspec, uri, packageName);
      if (!inputs.isFile(asset.file)) {
        throw FormatException('${pubspec.path}: shader ${uri.path} is missing from declared inputs; add it to assets or path_deps');
      }
      final key = asset.entryUri.path;
      final parent = p.dirname(asset.file);
      if (inputs.isDirectory(parent) && inputs.directoriesIn(parent).any(
          (dir) => _scaleDirectory.hasMatch(p.basename(dir)) && inputs.isFile(p.join(dir, p.basename(asset.file))))) {
        throw FormatException('${pubspec.path}: shader $key has unsupported resolution variants');
      }
      if (written.add(key)) declaredShaders.add((asset, key, pubspec));
      else if (assetFiles.contains(p.normalize(p.absolute(asset.file)))) {
        throw FormatException('${pubspec.path}: shader $key is also declared as an asset');
      }
      assets[key] = [key];
    }
    for (final (_, files) in families) {
      for (final (path, _, _) in files) {
        final uri = _parseAssetUri(path, pubspec);
        final asset = _resolveAsset(pubspec, uri, packageName);
        if (!inputs.isFile(asset.file)) {
          throw FormatException('${pubspec.path}: flutter.fonts asset ${uri.path} does not exist');
        }
        final entry = asset.entryUri.path;
        _copy(File(asset.file), entry);
        assets[entry] = [entry];
      }
    }
  }

  bool _matchesPlatform(Object? entry) {
    if (entry is! Map || options['target-os'] == 'tester') return true;
    final platforms = (entry['platforms'] as List?) ?? const [];
    return platforms.isEmpty || platforms.contains(options['target-os']);
  }

  /// The `lib` directory `packages/<name>/...` asset paths resolve against.
  String? _packageLib(File pubspec, Uri uri) {
    final package = uri.pathSegments.length > 1 ? packages[uri.pathSegments[1]] : null;
    if (package == null || package.packageUri.scheme != 'file') {
      stderr.writeln('${pubspec.path}: Error detected in pubspec.yaml:\nCould not resolve package for asset $uri.');
      return null;
    }
    return p.fromUri(package.packageUri);
  }

  /// Flutter's _resolveAsset: a `packages/` path that is not a local file names another package.
  _Asset _resolveAsset(File pubspec, Uri uri, String? packageName) {
    final baseDir = p.dirname(pubspec.absolute.path);
    final segments = uri.pathSegments;
    if (segments.first == 'packages' && !inputs.isFile(p.join(baseDir, p.fromUri(uri)))) {
      final packageLib = _packageLib(pubspec, uri);
      if (packageLib != null) return _Asset(packageLib, uri, Uri(pathSegments: segments.sublist(2)));
    }
    return _Asset(
      baseDir,
      packageName == null ? uri : Uri(pathSegments: ['packages', packageName, ...segments]),
      uri,
    );
  }

  /// Flutter's _parseAssetsFromFolder: the directory's files, without subdirectories.
  void _addDirectory(File pubspec, Uri uri, String? packageName) {
    final baseDir = p.dirname(pubspec.absolute.path);
    final local = p.join(baseDir, p.fromUri(uri));
    final segments = uri.pathSegments;
    String? packageLib;
    if (segments.length >= 2 && segments[1].isNotEmpty && segments.first == 'packages' && !inputs.isDirectory(local)) {
      packageLib = _packageLib(pubspec, uri);
      if (packageLib == null) return;
    }
    final directory = packageLib == null ? local : p.join(packageLib, p.joinAll(segments.sublist(2)));
    if (!inputs.isDirectory(directory)) {
      stderr.writeln('Error: unable to find directory entry in pubspec.yaml: $directory');
      return;
    }
    for (final file in inputs.filesIn(directory)) {
      final fileUri = packageLib == null
          ? p.toUri(p.relative(file, from: baseDir))
          : Uri(pathSegments: ['packages', segments[1], ...p.split(p.relative(file, from: packageLib))]);
      _addAsset(pubspec, _resolveAsset(pubspec, fileUri, packageName));
    }
  }

  /// The asset and its resolution variants, keyed and stored under encoded paths.
  void _addAsset(File pubspec, _Asset asset) {
    final source = asset.file;
    final parent = p.dirname(source);
    final basename = p.basename(source);
    final paths = [
      if (inputs.isFile(source)) source,
      if (inputs.isDirectory(parent))
        for (final scale in inputs.directoriesIn(parent))
          if (_scaleDirectory.hasMatch(p.basename(scale)))
            for (final file in inputs.filesIn(scale))
              if (p.basename(file) == basename) file,
    ];
    if (paths.isEmpty) {
      throw FormatException(
        '${pubspec.path}: declared asset ${asset.relativeUri.path} and its variants were not found',
      );
    }
    final prefix = asset.prefix;
    final variants = <String>[];
    for (final path in paths) {
      assetFiles.add(p.normalize(p.absolute(path)));
      final relative = p.toUri(p.relative(path, from: asset.baseDir));
      final entry = (prefix == null ? relative : prefix.resolveUri(relative)).path;
      variants.add(entry);
      _copy(File(path), entry);
    }
    assets[asset.entryUri.path] = variants;
  }

  /// Flutter stores each entry under its encoded path, e.g. `my%20file.png`.
  void _copy(File source, String encodedPath) {
    if (!written.add(encodedPath)) return;
    pendingCopies.add((source, encodedPath));
  }

  /// FontManifest families; a dependency's are namespaced as `packages/<name>/`.
  List<Map<String, Object?>> _fonts(List<_FontFamily> families, File pubspec, String? packageName) => [
        for (final (family, files) in families)
          {
            'family': packageName == null ? family : 'packages/$packageName/$family',
            'fonts': [
              for (final (path, weight, style) in files)
                {
                  if (weight != null) 'weight': weight,
                  if (style != null) 'style': style,
                  'asset': (packageName == null
                          ? _parseAssetUri(path, pubspec)
                          : _packageFontAsset(_parseAssetUri(path, pubspec), packageName))
                      .path,
                },
            ],
          },
      ];

  /// Flutter's _parsePackageFonts: a `packages/` path keeps its form unless the
  /// file exists in the declaring package.
  Uri _packageFontAsset(Uri asset, String packageName) {
    final local = packages[packageName]!.packageUri.resolve('../${asset.path}');
    if (asset.pathSegments.first == 'packages' && !inputs.isFile(p.fromUri(local))) {
      return asset;
    }
    return Uri(pathSegments: ['packages', packageName, ...asset.pathSegments]);
  }

  String _notices() {
    final notices = <String, Set<String>>{};
    for (final package in packages.entries) {
      if (package.value.root.scheme != 'file') continue;
      final root = Directory.fromUri(package.value.root).path;
      final notice = p.join(root, 'NOTICES');
      final license = p.join(root, 'LICENSE');
      final file = inputs.isFile(notice) ? notice : license;
      if (!inputs.isFile(file)) continue;
      final sections = File(file).readAsStringSync().split(_licenseSeparator);
      for (final section in sections) {
        var names = <String>[];
        var text = section;
        if (sections.length > 1) {
          final split = section.indexOf('\n\n');
          if (split >= 0) {
            names = section.substring(0, split).split('\n');
            text = section.substring(split + 2);
          }
        }
        notices.putIfAbsent(text, () => <String>{}).addAll(names.isEmpty ? [package.key] : names);
      }
    }
    final rows = notices.entries.map((entry) {
      final names = entry.value.toList()..sort();
      return '${names.join('\n')}\n\n${entry.key}';
    }).toList()..sort();
    for (final licenses in packageLicenses.values) {
      for (final license in licenses) rows.add(File(license).readAsStringSync());
    }
    return rows.join(_licenseSeparator);
  }

  /// Sorted by encoded key, then decoded, as Flutter's AssetManifest.bin.
  Map<String, Object?> _binaryManifest() {
    final result = <String, Object?>{};
    for (final key in assets.keys.toList()..sort()) {
      result[Uri.decodeFull(key)] = [
        for (final variant in assets[key]!) _manifestVariant(Uri.decodeFull(variant)),
      ];
    }
    return result;
  }

  /// Flutter's parseScale re-parses the decoded path; mirrored for byte parity.
  Map<String, Object?> _manifestVariant(String asset) {
    final segments = Uri.parse(asset).pathSegments;
    final scale = segments.length > 1 ? _scaleDirectory.firstMatch(segments[segments.length - 2]) : null;
    return {'asset': asset, if (scale != null) 'dpr': double.parse(scale.group(1)!)};
  }
}

List<String> _strings(Object? value) => value == null
    ? []
    : _list(value, 'dependency list')
        .map((entry) => _requiredString(entry, 'dependency name'))
        .toList();

Uint8List _encodeMessageCodec(Object? value) {
  final output = BytesBuilder(copy: false);
  void byte(int value) => output.addByte(value);
  void size(int value) {
    if (value < 254) {
      byte(value);
    } else if (value <= 0xffff) {
      byte(254);
      output.add((ByteData(2)..setUint16(0, value, Endian.host)).buffer.asUint8List());
    } else {
      byte(255);
      output.add((ByteData(4)..setUint32(0, value, Endian.host)).buffer.asUint8List());
    }
  }
  void encode(Object? item) {
    if (item is String) {
      byte(7);
      final encoded = utf8.encode(item);
      size(encoded.length);
      output.add(encoded);
    } else if (item is double) {
      byte(6);
      while (output.length % 8 != 0) byte(0);
      output.add((ByteData(8)..setFloat64(0, item, Endian.host)).buffer.asUint8List());
    } else if (item is List) {
      byte(12);
      size(item.length);
      for (final element in item) encode(element);
    } else if (item is Map) {
      byte(13);
      size(item.length);
      item.forEach((key, value) { encode(key); encode(value); });
    } else {
      throw ArgumentError.value(item, 'value', 'unsupported StandardMessageCodec value');
    }
  }
  encode(value);
  return output.takeBytes();
}

(Map<String, String>, List<String>, _Inputs) _arguments(List<String> args) {
  const required = ['app-pubspec', 'package-config', 'package-graph', 'package-config-base', 'hook-packages', 'target-os', 'material-font', 'out', 'timing-output', 'impellerc', 'shader-lib', 'shader-args'];
  const optional = ['hook-outputs-manifest', 'native-assets-manifest', 'test-bundle'];
  final result = <String, String>{};
  final shaders = <String>[];
  final inputFiles = [for (final arg in args) if (arg.startsWith('--inputs=')) arg.substring('--inputs='.length)];
  if (inputFiles.length != 1) throw ArgumentError('expected one --inputs=<file>');
  final inputs = _Inputs(LineSplitter.split(File(inputFiles.single).readAsStringSync()));
  args = [for (final arg in args) if (!arg.startsWith('--inputs=')) arg];
  for (var i = 0; i < args.length; i += 2) {
    if (i + 1 >= args.length || !args[i].startsWith('--')) throw ArgumentError('expected --option value');
    final name = args[i].substring(2);
    if (name == 'shader') {
      shaders.add(args[i + 1]);
      continue;
    }
    if (!(required.contains(name) || optional.contains(name)) || result.containsKey(name)) throw ArgumentError('invalid option --$name');
    result[name] = args[i + 1];
  }
  for (final name in required) { if (!result.containsKey(name)) throw ArgumentError('missing --$name'); }
  return (result, shaders, inputs);
}

Future<void> main(List<String> args) async {
  try {
    final (options, shaders, inputs) = _arguments(args);
    await _Bundle(options, shaders, inputs).build();
  } on FormatException catch (error) {
    stderr.writeln('standalone_asset_payload: $error');
    exitCode = 1;
  } catch (error, stack) {
    stderr.writeln('standalone_asset_payload: unexpected error: $error');
    stderr.writeln(stack);
    exitCode = 1;
  }
}
