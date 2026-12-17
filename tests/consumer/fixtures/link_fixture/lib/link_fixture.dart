import 'dart:ffi';

import 'package:meta/meta.dart';
import 'package:record_use/record_use.dart';

@Native<Int32 Function()>(symbol: 'retained_alpha')
external int retainedAlpha();

@Native<Int32 Function()>(symbol: 'retained_beta')
external int retainedBeta();

class LinkFixture {
  @RecordUse()
  static int select(String which) =>
      which == 'alpha' ? retainedAlpha() : retainedBeta();
}
