import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:path/path.dart' as p;
import 'package:yaml/yaml.dart';

final _licenseSeparator = '\n${List<String>.filled(80, '-').join()}\n';
// Matches the dictionary used by Flutter's bundled notices writer.
const _zlibDictionary = 'copyrightsoftwaretothisinandorofthe';
final _scaleDirectory = RegExp(r'^(\d+(?:\.\d*)?)x$');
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

Uri _assetUri(String path, File pubspec) {
  final segments = p.split(path);
  final uri = Uri(pathSegments: path.endsWith(p.separator) ? [...segments, ''] : segments);
  if (p.isAbsolute(path) || segments.contains('..')) {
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
    fonts.addAll(_fonts(appFlutter['fonts']));
    for (final shader in shaders) {
      _copy(File(shader), 'shaders/${p.basename(shader)}');
    }

    for (final name in included) {
      if (name == appName) {
        _collectPackageLicenses(appPubspec, appFlutter, appName, p.dirname(appPubspec.absolute.path));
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
      _collectPackageLicenses(pubspec, flutter, name, root.path);
      _readAssets(pubspec, flutter, name);
      fonts.addAll(_packageFonts(flutter['fonts'], name));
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
    final order = <String>[rootName];
    final allPending = <String>[
      ...dependencies[rootName]!,
      ...devDependencies[rootName]!,
    ];
    for (var index = 0; index < allPending.length; index++) {
      final name = allPending[index];
      if (order.contains(name)) continue;
      order.add(name);
      final children = dependencies[name];
      if (children == null) throw StateError('package_graph missing $name');
      allPending.addAll(children);
    }
    final reachable = <String>{rootName};
    final productionPending = <String>[...dependencies[rootName]!];
    for (var index = 0; index < productionPending.length; index++) {
      final name = productionPending[index];
      if (!reachable.add(name)) continue;
      productionPending.addAll(dependencies[name] ?? const []);
    }
    return order.where(reachable.contains).toList();
  }

  void _collectPackageLicenses(
    File pubspec,
    Map<String, dynamic> flutter,
    String package,
    String root,
  ) {
    final licenses = flutter['licenses'];
    if (licenses == null) return;
    if (licenses is! List) {
      throw FormatException('${pubspec.path}: flutter.licenses must be a list');
    }
    packageLicenses[package] = [
      for (final item in licenses)
        p.join(root, _requiredString(item, '${pubspec.path}: flutter.licenses')),
    ];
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
          final directory = Directory(_resolve(pubspec, uri));
          for (final entity in directory.listSync(followLinks: true)) {
            if (entity is File) _addFile(pubspec, entity, packageName);
          }
        } else {
          _addAsset(pubspec, uri, packageName);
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
        final destination = _entry(uri, packageName);
        _copy(File(_resolve(pubspec, uri)), destination);
        assets[destination] = [destination];
      }
    }
  }

  String _resolve(File pubspec, Uri uri) {
    if (uri.pathSegments.length > 2 && uri.pathSegments.first == 'packages') {
      final package = packages[uri.pathSegments[1]];
      if (package == null) throw StateError('asset refers to unavailable package:${uri.pathSegments[1]}');
      final local = p.join(package.packageUri.toFilePath(), p.joinAll(uri.pathSegments.skip(2)));
      if (File(local).existsSync()) return local;
      final root = Directory.fromUri(package.root).path;
      return p.join(root, p.joinAll(uri.pathSegments.skip(2)));
    }
    return p.normalize(p.join(p.dirname(pubspec.absolute.path), uri.toFilePath()));
  }

  String _entry(Uri uri, String? packageName) {
    if (uri.pathSegments.isNotEmpty && uri.pathSegments.first == 'packages') return Uri.decodeFull(uri.path);
    if (packageName == null) return Uri.decodeFull(uri.path);
    return Uri.decodeFull(Uri(pathSegments: ['packages', packageName, ...uri.pathSegments]).path);
  }

  void _addFile(File pubspec, File file, String? packageName) {
    final relative = p.relative(file.path, from: p.dirname(pubspec.absolute.path));
    _addAsset(pubspec, Uri(pathSegments: p.split(relative)), packageName);
  }

  void _addAsset(File pubspec, Uri uri, String? packageName) {
    final source = _resolve(pubspec, uri);
    final entry = _entry(uri, packageName);
    final main = File(source);
    final variants = <String>[];
    if (main.existsSync()) {
      variants.add(entry);
      _copy(main, entry);
    }
    final parent = Directory(p.dirname(source));
    if (parent.existsSync()) {
      for (final scale in parent.listSync()) {
        if (scale is! Directory || !_scaleDirectory.hasMatch(p.basename(scale.path))) continue;
        for (final file in scale.listSync(followLinks: true)) {
          if (file is! File || p.basename(file.path) != p.basename(source)) continue;
          final suffix = p.relative(file.path, from: parent.path).replaceAll(p.separator, '/');
          final segments = Uri.parse(entry).pathSegments;
          final variant = Uri(pathSegments: [...segments.take(segments.length - 1), ...suffix.split('/')]).path;
          variants.add(variant);
          _copy(file, variant);
        }
      }
    }
    if (variants.isEmpty) {
      throw FormatException(
        '${pubspec.path}: declared asset ${uri.path} and its variants were not found',
      );
    }
    assets[entry] = variants;
  }

  void _copy(File source, String destination) {
    final target = File(p.join(output.path, p.fromUri(destination)));
    target.parent.createSync(recursive: true);
    source.copySync(target.path);
  }

  List<Map<String, Object?>> _fonts(Object? value) {
    if (value == null) return [];
    return _list(value, 'flutter.fonts').map((family) {
      final item = _mapValue(family, 'flutter.fonts family');
      return <String, Object?>{
        'family': item['family'],
        'fonts': _list(item['fonts'], 'flutter.fonts family.fonts').map((font) {
          final row = _mapValue(font, 'flutter.fonts font');
          return <String, Object?>{
            if (row.containsKey('weight')) 'weight': row['weight'],
            if (row.containsKey('style')) 'style': row['style'],
            'asset': _assetUri(
              _requiredString(row['asset'], 'flutter.fonts font.asset'),
              File(options['app-pubspec']!),
            ).path,
          };
        }).toList(),
      };
    }).toList();
  }

  List<Map<String, Object?>> _packageFonts(Object? value, String name) =>
      _fonts(value).map((family) => <String, Object?>{
        'family': 'packages/$name/${family['family']}',
        'fonts': _list(family['fonts'], 'package fonts').map((font) {
          final entry = _mapValue(font, 'package font').cast<String, Object?>();
          final assetPath = _requiredString(entry['asset'], 'package font.asset');
          final asset = _assetUri(assetPath, File(options['app-pubspec']!));
          entry['asset'] = asset.pathSegments.first == 'packages'
              ? asset.path
              : Uri(pathSegments: ['packages', name, ...asset.pathSegments]).path;
          return entry;
        }).toList(),
      }).toList();

  String _notices() {
    final notices = <String, Set<String>>{};
    for (final package in packages.entries) {
      if (package.value.root.scheme != 'file') continue;
      final root = Directory.fromUri(package.value.root).path;
      final notice = File(p.join(root, 'NOTICES'));
      final license = File(p.join(root, 'LICENSE'));
      final file = notice.existsSync() ? notice : license;
      if (file.existsSync()) {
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

  Map<String, Object?> _binaryManifest() {
    final result = <String, Object?>{};
    for (final key in assets.keys.toList()..sort()) {
      result[Uri.decodeFull(key)] = assets[key]!.map((asset) {
        final segments = Uri.parse(asset).pathSegments;
        final scale = segments.length > 1 ? _scaleDirectory.firstMatch(segments[segments.length - 2]) : null;
        return <String, Object?>{'asset': Uri.decodeFull(asset), if (scale != null) 'dpr': double.parse(scale.group(1)!)};
      }).toList();
    }
    return result;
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
