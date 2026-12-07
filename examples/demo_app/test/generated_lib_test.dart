import 'package:demo_app/gen_info.dart';
import 'package:demo_app/main.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('a generated lib source compiles with the package', () {
    expect(generatedGreeting, 'generated');
  });

  testWidgets('the generated greeting is displayed', (tester) async {
    await tester.pumpWidget(const Directionality(
      textDirection: TextDirection.ltr,
      child: GeneratedGreeting(),
    ));
    expect(find.text('generated'), findsOneWidget);
  });
}
