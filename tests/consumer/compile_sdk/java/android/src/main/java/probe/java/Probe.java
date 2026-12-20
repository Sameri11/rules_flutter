package probe.java;

import android.Manifest;
import io.flutter.embedding.engine.plugins.FlutterPlugin;

public class Probe implements FlutterPlugin {
  @Override public void onAttachedToEngine(FlutterPluginBinding binding) {}
  @Override public void onDetachedFromEngine(FlutterPluginBinding binding) {}
  public static String permission() { return Manifest.permission.ACCESS_LOCAL_NETWORK; }
}
