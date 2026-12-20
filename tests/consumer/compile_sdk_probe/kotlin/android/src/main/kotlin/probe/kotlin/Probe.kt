package probe.kotlin

import android.app.ActivityManager
import io.flutter.embedding.engine.plugins.FlutterPlugin

class Probe : FlutterPlugin {
    override fun onAttachedToEngine(binding: FlutterPlugin.FlutterPluginBinding) {}
    override fun onDetachedFromEngine(binding: FlutterPlugin.FlutterPluginBinding) {}
    fun id(task: ActivityManager.AppTask): Int = task.taskInfo.id
}
