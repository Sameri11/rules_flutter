import 'package:flutter/material.dart';
import 'main.dart';

void main() {
  print('EXPERIMENT alternate entrypoint define=${const String.fromEnvironment('EXPERIMENT_VALUE', defaultValue: 'missing')}');
  runApp(const MyApp());
}
