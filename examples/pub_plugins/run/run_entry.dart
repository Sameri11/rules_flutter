import 'package:flutter/material.dart';
import 'package:pub_plugins/main.dart' as app;
import 'package:pub_plugins/run_generated.dart';

void main() {
  debugPrint('RUN_PROOF entry define=${const String.fromEnvironment('RUN_PROOF_DEFINE')}');
  runApp(const RunProof());
}

class RunProof extends StatelessWidget {
  const RunProof({super.key});

  @override
  Widget build(BuildContext context) {
    debugPrint('RUN_PROOF source-initial $runGenerated define=${const String.fromEnvironment('RUN_PROOF_DEFINE')}');
    return const app.MyApp();
  }
}
