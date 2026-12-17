import 'package:flutter_test/flutter_test.dart';
import 'package:link_fixture/link_fixture.dart';

void main() {
  test('release link retains the native alpha entrypoint', () {
    expect(LinkFixture.select('alpha'), 1);
  });
}
