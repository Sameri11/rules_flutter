package probe.kotlin

import android.app.ActivityManager

class Probe {
    fun id(task: ActivityManager.AppTask): Int = task.taskInfo.id
}
