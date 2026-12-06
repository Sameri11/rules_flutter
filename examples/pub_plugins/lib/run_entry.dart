import 'package:flutter/foundation.dart';
import 'main.dart' as app;

void main() {
  debugPrint('RUN_PROOF entry define=${const String.fromEnvironment('RUN_PROOF_DEFINE')}');
  app.main();
}
