import 'package:flutter/material.dart';
import 'run_generated.dart';

void main() {
  runApp(const MaterialApp(home: Text('$runGenerated ${String.fromEnvironment('RUN_VALUE')}')));
}
