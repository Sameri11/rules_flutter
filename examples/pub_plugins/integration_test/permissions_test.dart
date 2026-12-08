import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:path_provider/path_provider.dart';
import 'package:permission_handler/permission_handler.dart';

// Each runner passes the grant state its setting must produce.
const expectGranted = bool.fromEnvironment('EXPECT_CAMERA_GRANTED');

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('CAMERA matches the runner permission setting', (tester) async {
    expect(const bool.hasEnvironment('EXPECT_CAMERA_GRANTED'), isTrue);
    final status = await Permission.camera.status;
    expect(status.isGranted, expectGranted, reason: 'CAMERA is $status');
  });

  testWidgets('starts without data from the previous run', (tester) async {
    final directory = await getApplicationDocumentsDirectory();
    final marker = File('${directory.path}/previous-run');
    expect(await marker.exists(), isFalse);
    await marker.writeAsString('written by this run');
  });
}
