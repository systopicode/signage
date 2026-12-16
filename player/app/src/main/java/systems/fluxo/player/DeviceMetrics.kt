package systems.fluxo.player

import android.app.ActivityManager
import android.hardware.usb.UsbManager
import android.content.Context
import android.os.HardwarePropertiesManager
import android.os.StatFs
import android.os.SystemClock
import kotlin.math.roundToInt
import org.json.JSONObject

/** Share one short-lived measurement between discovery and the two configuration views. */
internal class DeviceMetrics(private val context: Context) {
    private var measuredAt = -15_000L
    private var last = Reading(null, null)

    @Synchronized
    fun read(): Reading {
        val now = SystemClock.elapsedRealtime()
        if (now - measuredAt < 15_000) return last
        val temperature = try {
            context.getSystemService(HardwarePropertiesManager::class.java)?.getDeviceTemperatures(
                HardwarePropertiesManager.DEVICE_TEMPERATURE_CPU, HardwarePropertiesManager.TEMPERATURE_CURRENT,
            )?.filter { it in -40f..150f }?.maxOrNull()?.roundToInt()
        } catch (_: RuntimeException) {
            // Access requires device ownership and support varies by firmware.
            null
        }
        val disk = try {
            val fs = StatFs(context.filesDir.path)
            Disk(fs.totalBytes, fs.totalBytes - fs.freeBytes, fs.availableBytes)
                .takeIf { it.total > 0 && it.used in 0..it.total && it.free in 0..(it.total - it.used) }
        } catch (_: RuntimeException) {
            null
        }
        measuredAt = now
        val ram = runCatching {
            val info = ActivityManager.MemoryInfo()
            requireNotNull(context.getSystemService(ActivityManager::class.java)).getMemoryInfo(info)
            "${info.availMem / 1048576} / ${info.totalMem / 1048576} MiB"
        }.getOrDefault("Unavailable")
        val usb = runCatching {
            check(context.packageManager.hasSystemFeature(android.content.pm.PackageManager.FEATURE_USB_HOST))
            val devices = requireNotNull(context.getSystemService(UsbManager::class.java)).deviceList.values
            val classes = mapOf(1 to "Audio", 3 to "Input", 7 to "Printer", 8 to "Storage", 9 to "Hub", 14 to "Video")
            devices.joinToString(limit = 12) { device ->
                (0 until device.interfaceCount).mapNotNull { classes[device.getInterface(it).interfaceClass] }
                    .distinct().sorted().joinToString(" + ").ifEmpty { "Other" }
            }.ifEmpty { "None detected" }
        }.getOrDefault("Unavailable")
        val minutes = now / 60000
        return Reading(temperature, disk, "${minutes/1440} d ${minutes/60%24} h ${minutes%60} min", ram, usb).also { last = it }
    }

    data class Disk(val total: Long, val used: Long, val free: Long)

    data class Reading(val temperatureC: Int?, val disk: Disk?, val uptime: String = "Unavailable",
                       val memory: String = "Unavailable", val usb: String = "Unavailable") {
        val temperatureText get() = temperatureC?.let { "$it °C" } ?: "Unavailable"
        val storageText get() = disk?.run {
            fun gib(bytes: Long) = "%.1f GiB".format(bytes / 1073741824.0)
            "${gib(used)} of ${gib(total)} used (${(100.0 * used / total).roundToInt()}%) · ${gib(free)} free"
        } ?: "Unavailable"

        fun reportTo(state: JSONObject) {
            state.put("overview", JSONObject().put("uptime", uptime).put("memory", memory).put("usb", usb))
            temperatureC?.let { state.put("temperatureC", it) }
            disk?.run {
                state.put("disk", JSONObject().put("total", total).put("used", used).put("free", free))
            }
        }
    }
}
