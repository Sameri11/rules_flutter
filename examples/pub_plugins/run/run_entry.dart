import 'package:flutter/material.dart';
import '../lib/main.dart' as app;
import '../lib/run_generated.dart';

void main() {
  debugPrint('RUN_PROOF entry define=${const String.fromEnvironment('RUN_PROOF_DEFINE')}');
  runApp(const RunProof());
}

class RunProof extends StatelessWidget {
  const RunProof({super.key});

  @override
  Widget build(BuildContext context) {
    debugPrint('RUN_PROOF source-initial $runGenerated');
    return const app.MyApp();
  }
}
