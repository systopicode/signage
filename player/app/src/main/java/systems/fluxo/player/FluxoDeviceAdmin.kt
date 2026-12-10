package systems.fluxo.player

import android.app.Activity
import android.app.ActivityManager
import android.app.admin.DeviceAdminReceiver
import android.app.admin.DevicePolicyManager
import android.content.BroadcastReceiver
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.BatteryManager
import android.os.Build
import android.provider.Settings
import android.util.Log

class FluxoDeviceAdmin : DeviceAdminReceiver() {
    override fun onLockTaskModeEntering(context: Context, intent: Intent, pkg: String) {
        if (pkg == context.packageName) KioskPowerPolicy(context).keepAwakeOnPower()
    }

    override fun onLockTaskModeExiting(context: Context, intent: Intent) {
        val tasks = context.getSystemService(ActivityManager::class.java)
        if (tasks?.lockTaskModeState != ActivityManager.LOCK_TASK_MODE_LOCKED) {
            KioskPowerPolicy(context).restore()
        }
    }
}

class PlayerStartupReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != Intent.ACTION_BOOT_COMPLETED && intent.action != Intent.ACTION_MY_PACKAGE_REPLACED) return
        val policy = context.getSystemService(DevicePolicyManager::class.java)
        if (policy?.isDeviceOwnerApp(context.packageName) != true) return
        if (PlayerSettings(context).deviceId == null && !PlayerOfficeProfile.installed(context)) return
        context.startActivity(Intent(context, PlayerActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    }
}

internal class KioskMode(private val activity: Activity) {
    private val policy = activity.getSystemService(DevicePolicyManager::class.java)
    private val tasks = activity.getSystemService(ActivityManager::class.java)
    private val admin = ComponentName(activity, FluxoDeviceAdmin::class.java)
    private val power = KioskPowerPolicy(activity)

    val locked: Boolean get() = tasks?.lockTaskModeState == ActivityManager.LOCK_TASK_MODE_LOCKED
    val ownsDevice: Boolean get() = policy?.isDeviceOwnerApp(activity.packageName) == true
    val available: Boolean get() = ownsDevice || policy?.isLockTaskPermitted(activity.packageName) == true
    val staysAwakeOnPower: Boolean get() = locked && power.active

    fun enter() {
        if (activity.isFinishing) return
        val devicePolicy = policy ?: return
        try {
            if (ownsDevice) {
                val permitted = devicePolicy.getLockTaskPackages(admin)
                if (activity.packageName !in permitted) {
                    devicePolicy.setLockTaskPackages(admin, arrayOf(activity.packageName))
                }
                if (devicePolicy.getLockTaskFeatures(admin) != DevicePolicyManager.LOCK_TASK_FEATURE_NONE) {
                    devicePolicy.setLockTaskFeatures(admin, DevicePolicyManager.LOCK_TASK_FEATURE_NONE)
                }
            }
            if (!locked && devicePolicy.isLockTaskPermitted(activity.packageName)) activity.startLockTask()
            if (locked) power.keepAwakeOnPower()
        } catch (rejected: SecurityException) {
            Log.w("FluxoKiosk", "Android rejected the configured kiosk policy", rejected)
        }
    }

    fun leave(): Boolean {
        return try {
            if (locked) activity.stopLockTask()
            power.restore()
            true
        } catch (rejected: SecurityException) {
            Log.w("FluxoKiosk", "Android rejected the kiosk exit", rejected)
            false
        }
    }

    fun reboot(): Boolean {
        val devicePolicy = policy ?: return false
        if (!ownsDevice) return false
        return try {
            devicePolicy.reboot(admin)
            true
        } catch (rejected: SecurityException) {
            Log.w("FluxoKiosk", "Android rejected the requested reboot", rejected)
            false
        } catch (busy: IllegalStateException) {
            Log.w("FluxoKiosk", "Android cannot reboot right now", busy)
            false
        }
    }
}

private class KioskPowerPolicy(private val context: Context) {
    private val policy = context.getSystemService(DevicePolicyManager::class.java)
    private val admin = ComponentName(context, FluxoDeviceAdmin::class.java)
    private val snapshot = context.getSharedPreferences("kiosk_power", Context.MODE_PRIVATE)
    private val setting = Settings.Global.STAY_ON_WHILE_PLUGGED_IN
    private val powerSources = BatteryManager.BATTERY_PLUGGED_AC or BatteryManager.BATTERY_PLUGGED_USB or
        BatteryManager.BATTERY_PLUGGED_WIRELESS or
        (if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) BatteryManager.BATTERY_PLUGGED_DOCK else 0)

    val active: Boolean
        get() = (readSetting()?.toIntOrNull() ?: 0) and powerSources == powerSources

    fun keepAwakeOnPower() {
        if (policy?.isDeviceOwnerApp(context.packageName) != true) return
        val current = readSetting()
        val savedTarget = snapshot.getString("target", null)
        if (savedTarget != null) {
            // Retry an interrupted write without replacing the original snapshot or an external override.
            if (current == snapshot.getString("previous", null) && current != savedTarget) writeSetting(savedTarget)
            return
        }

        val mask = current?.toIntOrNull() ?: 0
        val target = mask or powerSources
        if (target == mask) return
        val saved = snapshot.edit().putString("previous", current).putString("target", target.toString()).commit()
        if (saved) writeSetting(target.toString())
        else Log.w("FluxoKiosk", "Could not save the previous Android power setting")
    }

    fun restore() {
        if (policy?.isDeviceOwnerApp(context.packageName) != true) return
        val target = snapshot.getString("target", null) ?: return
        // Leave subsequent changes by an administrator in place.
        if (readSetting() == target && !writeSetting(snapshot.getString("previous", null))) return
        snapshot.edit().clear().apply()
    }

    private fun readSetting(): String? = Settings.Global.getString(context.contentResolver, setting)

    private fun writeSetting(value: String?): Boolean {
        val devicePolicy = policy ?: return false
        return try {
            devicePolicy.setGlobalSetting(admin, setting, value)
            readSetting() == value
        } catch (rejected: SecurityException) {
            Log.w("FluxoKiosk", "Android rejected the kiosk power setting", rejected)
            false
        } catch (rejected: IllegalArgumentException) {
            Log.w("FluxoKiosk", "The device does not support the kiosk power setting", rejected)
            false
        }
    }
}
