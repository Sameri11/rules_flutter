import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:path/path.dart' as p;
import 'package:yaml/yaml.dart';

final _licenseSeparator = '\n${List<String>.filled(80, '-').join()}\n';
// Matches the dictionary used by Flutter's bundled notices writer.
const _zlibDictionary = 'copyrightsoftwaretothisinandorofthe';
// Flutter's resolution-variant directory pattern; unanchored at the start, so `res_2x` matches.
final _scaleDirectory = RegExp(r'/?(\d+(\.\d*)?)x$');
const _rejectedFeatures = {
  'shaders': 'shaders:',
  'flavors': 'flavors:',
  'default-flavor': 'default-flavor:',
  'deferred-components': 'deferred-components:',
  'transformers': 'transformers:',
  'asset:platforms': 'platform-conditional assets',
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

Map<String, dynamic> _readYaml(File file) =>
    _map(loadYaml(file.readAsStringSync()), file.path);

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
Uri _assetUri(String path, File pubspec) {
  final Uri uri;
  try {
    uri = Uri.parse(path);
  } on FormatException catch (error) {
    throw FormatException('${pubspec.path}: invalid asset path $path: ${error.message}');
  }
  final file = p.normalize(p.fromUri(uri));
  if (uri.hasScheme || uri.hasAuthority || p.isAbsolute(file) || p.split(file).first == '..') {
    throw FormatException('${pubspec.path}: invalid asset path $path');
  }
  return uri;
}

class _Bundle {
  _Bundle(this.options, this.shaders);
  final Map<String, String> options;
  final List<String> shaders;
  final Map<String, _Package> packages = {};
  final Map<String, List<String>> assets = {};
  final Map<String, List<String>> packageLicenses = {};
  final List<Map<String, Object?>> fonts = [];
  late final Directory output = Directory(options['out']!)..createSync(recursive: true);

  void build() {
    final appPubspec = File(options['app-pubspec']!);
    final app = _readYaml(appPubspec);
    final appName = _requiredString(app['name'], '${appPubspec.path}: name');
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
    _checkEligibility(
      appName,
      appPubspec,
      app,
      included,
      _mapValue(jsonDecode(options['hook-packages']!), 'hook package versions'),
      _hookRecipeCoverage(),
    );
    final appFlutter = _flutter(app, appPubspec);
    _readAssets(appPubspec, appFlutter, null);
    if (appFlutter['uses-material-design'] == true) {
      _copy(File(options['material-font']!), 'fonts/MaterialIcons-Regular.otf');
      fonts.add({'family': 'MaterialIcons', 'fonts': [{'asset': 'fonts/MaterialIcons-Regular.otf'}]});
    }
    fonts.addAll(_fonts(appFlutter['fonts'], appPubspec, null));
    for (final shader in shaders) {
      _copy(File(shader), 'shaders/${p.basename(shader)}');
    }

    for (final name in included) {
      if (name == appName) {
        _collectPackageLicenses(appPubspec, appFlutter, appName, appPubspec.absolute.parent.uri, isApp: true);
        continue;
      }
      final package = packages[name];
      if (package == null || package.root.scheme != 'file') {
        throw StateError('package_config.json has no file package named $name');
      }
      final root = Directory.fromUri(package.root);
      final pubspec = File(p.join(root.path, 'pubspec.yaml'));
      if (!pubspec.existsSync()) {
        throw StateError('package $name is missing its declared pubspec.yaml input');
      }
      final document = _readYaml(pubspec);
      final flutter = _flutter(document, pubspec);
      _collectPackageLicenses(pubspec, flutter, name, package.root, isApp: false);
      _readAssets(pubspec, flutter, name);
      fonts.addAll(_fonts(flutter['fonts'], pubspec, name));
    }
    final binary = _encodeMessageCodec(_binaryManifest());
    File(p.join(output.path, 'AssetManifest.bin')).writeAsBytesSync(binary);
    File(p.join(output.path, 'FontManifest.json')).writeAsStringSync(jsonEncode(fonts));
    final notices = _notices();
    // Flutter writes the notices archive as level-9 gzip with this dictionary.
    final compressed = ZLibEncoder(dictionary: utf8.encode(_zlibDictionary), gzip: true, level: 9).convert(utf8.encode(notices));
    File(p.join(output.path, 'NOTICES.Z')).writeAsBytesSync(compressed);
    File(p.join(output.path, 'NativeAssetsManifest.json')).writeAsStringSync('{"format-version":[1,0,0],"native-assets":{}}');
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
    if (!dependencies.containsKey(rootName)) throw StateError('package_graph missing $rootName');
    // Flutter's computeTransitiveDependencies: a LIFO walk, so the last-listed
    // dependency comes first; fonts and extra licenses follow this order.
    final order = <String>{rootName};
    final pending = <String>[
      ...dependencies[rootName]!,
      ...devDependencies[rootName]!,
    ];
    while (pending.isNotEmpty) {
      final name = pending.removeLast();
      if (!order.add(name)) continue;
      final children = dependencies[name];
      if (children == null) throw StateError('package_graph missing $name');
      pending.addAll(children);
    }
    final reachable = <String>{};
    pending.add(rootName);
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
    final licenses = flutter['licenses'];
    if (licenses == null) return;
    if (licenses is! List) {
      throw FormatException('${pubspec.path}: flutter.licenses must be a list');
    }
    final rootPath = p.normalize(p.fromUri(root));
    packageLicenses[package] = [
      for (final item in licenses)
        _licensePath(pubspec, package, root, rootPath, _requiredString(item, '${pubspec.path}: flutter.licenses'), isApp),
    ];
  }

  String _licensePath(File pubspec, String package, Uri root, String rootPath, String relative, bool isApp) {
    final path = p.normalize(p.fromUri(root.resolve(relative)));
    // As Flutter: only a dependency's license paths must stay inside its package.
    if (!isApp && path != rootPath && !p.isWithin(rootPath, path)) {
      throw FormatException(
        '${pubspec.path}: package "$package" specified a license path "$relative" that escapes its package directory',
      );
    }
    if (!File(path).existsSync()) {
      throw FormatException(
        '${pubspec.path}: package $package specified an additional license at $path, but this file does not exist',
      );
    }
    return path;
  }

  void _checkEligibility(
    String appName,
    File appPubspec,
    Map<String, dynamic> appDocument,
    List<String> included,
    Map<String, dynamic> hookPackages,
    Map<String, dynamic> coveredVersions,
  ) {
    for (final name in included) {
      final pubspec = name == appName
          ? appPubspec
          : File(p.join(Directory.fromUri(packages[name]!.root).path, 'pubspec.yaml'));
      if (!pubspec.existsSync()) {
        throw StateError('package $name is missing its declared pubspec.yaml input');
      }
      final document = name == appName ? appDocument : _readYaml(pubspec);
      final flutter = _flutter(document, pubspec);
      for (final entry in _rejectedFeatures.entries) {
        if (flutter.containsKey(entry.key)) {
          throw FormatException('${pubspec.path}: ${entry.value} is not supported by standalone assets');
        }
      }
      final assets = flutter['assets'];
      if (assets is List) {
        for (final asset in assets) {
          if (asset is! Map) continue;
          for (final key in asset.keys) {
            if (key == 'path') continue;
            final feature = _rejectedFeatures['asset:$key'] ?? 'asset option $key';
            throw FormatException(
              '${pubspec.path}: $feature are not supported by standalone assets',
            );
          }
        }
      }
    }
    for (final entry in hookPackages.entries) {
      final recipeVersion = coveredVersions[entry.key];
      if (recipeVersion == null) {
        throw FormatException('hook package ${entry.key} has no empty = True recipe for Target OS ${options['target-os']}');
      }
      if (entry.value != recipeVersion) {
        throw FormatException('hook package ${entry.key} version ${entry.value} is not covered by its empty = True recipe (checked $recipeVersion)');
      }
    }
  }

  /// Package name to the version its `empty = True` recipe checked; none without a coverage file.
  Map<String, dynamic> _hookRecipeCoverage() {
    final path = options['hook-recipe-coverage'];
    if (path == null) return {};
    final coverage = _readJson(File(path));
    final targetOs = _requiredString(coverage['target_os'], '$path: target_os');
    if (targetOs != options['target-os']) {
      throw FormatException('$path: hook recipe coverage is for Target OS $targetOs, not ${options['target-os']}');
    }
    return _mapValue(coverage['packages'], '$path: packages');
  }

  Map<String, dynamic> _flutter(Map<String, dynamic> document, File pubspec) {
    final value = document['flutter'];
    if (value == null) return {};
    return _map(value, '${pubspec.path}: flutter');
  }

  void _readAssets(File pubspec, Map<String, dynamic> flutter, String? packageName) {
    final entries = flutter['assets'];
    if (entries != null) {
      if (entries is! List) throw FormatException('${pubspec.path}: flutter.assets must be a list');
      for (final item in entries) {
        final assetContext = '${pubspec.path}: flutter.assets entry';
        final path = item is String
            ? item
            : _requiredString(_mapValue(item, assetContext)['path'], '$assetContext.path');
        final uri = _assetUri(path, pubspec);
        if (uri.path.endsWith('/')) {
          _addDirectory(pubspec, uri, packageName);
        } else {
          _addAsset(pubspec, _resolveAsset(pubspec, uri, packageName));
        }
      }
    }
    final fontEntries = flutter['fonts'];
    if (fontEntries == null) return;
    if (fontEntries is! List) throw FormatException('${pubspec.path}: flutter.fonts must be a list');
    for (final family in fontEntries) {
      final familyContext = '${pubspec.path}: flutter.fonts[$family]';
      final familyMap = _mapValue(family, familyContext);
      final fonts = _list(familyMap['fonts'], '$familyContext.fonts');
      for (final font in fonts) {
        final fontMap = _mapValue(font, '$familyContext.fonts entry');
        final uri = _assetUri(
          _requiredString(fontMap['asset'], '$familyContext.fonts.asset'),
          pubspec,
        );
        final asset = _resolveAsset(pubspec, uri, packageName);
        final file = File(asset.file);
        if (!file.existsSync()) {
          throw FormatException('${pubspec.path}: flutter.fonts asset ${uri.path} does not exist');
        }
        final entry = asset.entryUri.path;
        _copy(file, entry);
        assets[entry] = [entry];
      }
    }
  }

  /// The `lib` directory `packages/<name>/...` asset paths resolve against.
  String _packageLib(File pubspec, Uri uri) {
    final package = uri.pathSegments.length > 1 ? packages[uri.pathSegments[1]] : null;
    if (package == null || package.packageUri.scheme != 'file') {
      throw FormatException('${pubspec.path}: could not resolve package for asset ${uri.path}');
    }
    return p.fromUri(package.packageUri);
  }

  /// Flutter's _resolveAsset: a `packages/` path that is not a local file names another package.
  _Asset _resolveAsset(File pubspec, Uri uri, String? packageName) {
    final baseDir = p.dirname(pubspec.absolute.path);
    final segments = uri.pathSegments;
    if (segments.first == 'packages' && !File(p.join(baseDir, p.fromUri(uri))).existsSync()) {
      return _Asset(_packageLib(pubspec, uri), uri, Uri(pathSegments: segments.sublist(2)));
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
    final packageLib = segments.length >= 2 &&
            segments[1].isNotEmpty &&
            segments.first == 'packages' &&
            !Directory(local).existsSync()
        ? _packageLib(pubspec, uri)
        : null;
    final directory = Directory(
      packageLib == null ? local : p.join(packageLib, p.joinAll(segments.sublist(2))),
    );
    if (!directory.existsSync()) {
      throw FormatException('${pubspec.path}: flutter.assets directory ${uri.path} does not exist');
    }
    for (final file in directory.listSync().whereType<File>()) {
      final fileUri = packageLib == null
          ? p.toUri(p.relative(file.path, from: baseDir))
          : Uri(pathSegments: ['packages', segments[1], ...p.split(p.relative(file.path, from: packageLib))]);
      _addAsset(pubspec, _resolveAsset(pubspec, fileUri, packageName));
    }
  }

  /// The asset and its resolution variants, keyed and stored under encoded paths.
  void _addAsset(File pubspec, _Asset asset) {
    final source = asset.file;
    final parent = Directory(p.dirname(source));
    final basename = p.basename(source);
    final paths = [
      if (File(source).existsSync()) source,
      if (parent.existsSync())
        for (final scale in parent.listSync().whereType<Directory>())
          if (_scaleDirectory.hasMatch(p.basename(scale.path)))
            for (final file in scale.listSync().whereType<File>())
              if (p.basename(file.path) == basename) file.path,
    ];
    if (paths.isEmpty) {
      throw FormatException(
        '${pubspec.path}: declared asset ${asset.relativeUri.path} and its variants were not found',
      );
    }
    final prefix = asset.prefix;
    final variants = <String>[];
    for (final path in paths) {
      final relative = p.toUri(p.relative(path, from: asset.baseDir));
      final entry = (prefix == null ? relative : prefix.resolveUri(relative)).path;
      variants.add(entry);
      _copy(File(path), entry);
    }
    assets[asset.entryUri.path] = variants;
  }

  /// Flutter stores each entry under its encoded path, e.g. `my%20file.png`.
  void _copy(File source, String encodedPath) {
    final target = File(p.joinAll([output.path, ...encodedPath.split('/')]));
    target.parent.createSync(recursive: true);
    source.copySync(target.path);
  }

  /// FontManifest families; a dependency's are namespaced as `packages/<name>/`.
  List<Map<String, Object?>> _fonts(Object? value, File pubspec, String? packageName) {
    if (value == null) return [];
    final context = '${pubspec.path}: flutter.fonts';
    return _list(value, context).map((family) {
      final item = _mapValue(family, '$context family');
      return <String, Object?>{
        'family': packageName == null ? item['family'] : 'packages/$packageName/${item['family']}',
        'fonts': _list(item['fonts'], '$context family.fonts').map((font) {
          final row = _mapValue(font, '$context font');
          final asset = _assetUri(_requiredString(row['asset'], '$context font.asset'), pubspec);
          return <String, Object?>{
            if (row.containsKey('weight')) 'weight': row['weight'],
            if (row.containsKey('style')) 'style': row['style'],
            'asset': (packageName == null ? asset : _packageFontAsset(asset, packageName)).path,
          };
        }).toList(),
      };
    }).toList();
  }

  /// Flutter's _parsePackageFonts: a `packages/` path keeps its form unless the
  /// file exists in the declaring package.
  Uri _packageFontAsset(Uri asset, String packageName) {
    final local = packages[packageName]!.packageUri.resolve('../${asset.path}');
    if (asset.pathSegments.first == 'packages' && !File(p.fromUri(local)).existsSync()) {
      return asset;
    }
    return Uri(pathSegments: ['packages', packageName, ...asset.pathSegments]);
  }

  String _notices() {
    final notices = <String, Set<String>>{};
    for (final package in packages.entries) {
      if (package.value.root.scheme != 'file') continue;
      final root = Directory.fromUri(package.value.root).path;
      final notice = File(p.join(root, 'NOTICES'));
      final license = File(p.join(root, 'LICENSE'));
      final file = notice.existsSync() ? notice : license;
      if (!file.existsSync()) continue;
      final sections = file.readAsStringSync().split(_licenseSeparator);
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
    // Paths were checked to exist when collected.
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
      // Flutter's StandardMessageCodec writes native-endian size words.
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
      // StandardMessageCodec aligns doubles to eight-byte boundaries.
      while (output.length % 8 != 0) byte(0);
      // Match Flutter's native-endian StandardMessageCodec encoding.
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

(Map<String, String>, List<String>) _arguments(List<String> args) {
  const required = ['app-pubspec', 'package-config', 'package-graph', 'package-config-base', 'hook-packages', 'target-os', 'material-font', 'out'];
  const optional = ['hook-recipe-coverage'];
  final result = <String, String>{};
  final shaders = <String>[];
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
  return (result, shaders);
}

void main(List<String> args) {
  try {
    final (options, shaders) = _arguments(args);
    _Bundle(options, shaders).build();
  } on FormatException catch (error) {
    stderr.writeln('standalone_asset_payload: $error');
    exitCode = 1;
  } catch (error, stack) {
    stderr.writeln('standalone_asset_payload: unexpected error: $error');
    stderr.writeln(stack);
    exitCode = 1;
  }
}
