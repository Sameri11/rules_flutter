import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:path_provider/path_provider.dart';
import 'package:permission_handler/permission_handler.dart';

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('starts without data from the previous run', (tester) async {
    final status = await Permission.camera.status;
    print('CAMERA permission: $status');
    expect(status.isGranted, const bool.fromEnvironment('EXPECT_CAMERA_GRANTED'));
    final directory = await getApplicationDocumentsDirectory();
    final marker = File('${directory.path}/previous-run');
    expect(await marker.exists(), isFalse);
    await marker.writeAsString('written by this run');
  });
}
