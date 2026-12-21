import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('Material 3 InkSparkle loads its shader', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        theme: ThemeData(useMaterial3: true),
        home: Scaffold(
          body: Center(
            child: ElevatedButton(
              onPressed: () {},
              child: const Text('tap'),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('tap'));
    await tester.pump(const Duration(milliseconds: 100));
  });
}
