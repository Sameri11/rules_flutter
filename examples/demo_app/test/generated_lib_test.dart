import 'package:demo_app/gen_info.dart';
import 'package:demo_app/main.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('a generated lib source compiles with the package', () {
    expect(generatedGreeting, 'generated');
  });

  testWidgets('the app displays the generated greeting', (tester) async {
    await tester.pumpWidget(const MyApp());
    expect(find.textContaining('generated'), findsOneWidget);
  });
}
