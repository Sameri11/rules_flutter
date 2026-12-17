import 'package:flutter/material.dart';
import 'package:link_fixture/link_fixture.dart';

void main() => runApp(const LinkApp());

class LinkApp extends StatelessWidget {
  const LinkApp({super.key});

  @override
  Widget build(BuildContext context) => MaterialApp(
        home: Scaffold(
          body: Center(child: Text('${LinkFixture.select('alpha')}')),
        ),
      );
}
