import 'package:flutter/material.dart';
import 'package:link_fixture/link_fixture.dart';

void main() {
  final value = LinkFixture.select('alpha');
  debugPrint('STANDALONE_LINK_ALPHA=$value');
  runApp(LinkApp(value: value));
}

class LinkApp extends StatelessWidget {
  const LinkApp({super.key, required this.value});

  final int value;

  @override
  Widget build(BuildContext context) => MaterialApp(
        home: Scaffold(
          body: Center(child: Text('$value')),
        ),
      );
}
