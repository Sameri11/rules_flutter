import 'package:flutter_test/flutter_test.dart';
import 'package:hello_bazel/main.dart';

void main() {
  testWidgets('the app greets the user', (tester) async {
    await tester.pumpWidget(const MainApp());
    expect(find.text('Hello World!'), findsOneWidget);
  });
}
