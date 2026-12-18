import 'package:flutter_test/flutter_test.dart';
import 'package:sqlite3/sqlite3.dart';

void main() {
  test('sqlite3 native assets load and execute a query', () {
    expect(sqlite3.version.libVersion, isNotEmpty);
    final database = sqlite3.openInMemory();
    addTearDown(database.dispose);
    expect(database.select('SELECT 1 + 41 AS answer').single['answer'], 42);
  });
}
