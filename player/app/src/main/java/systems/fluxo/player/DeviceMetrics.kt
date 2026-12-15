package systems.fluxo.player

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
        return Reading(temperature, disk).also { last = it }
    }

    data class Disk(val total: Long, val used: Long, val free: Long)

    data class Reading(val temperatureC: Int?, val disk: Disk?) {
        val temperatureText get() = temperatureC?.let { "$it °C" } ?: "Unavailable"
        val storageText get() = disk?.run {
            fun gib(bytes: Long) = "%.1f GiB".format(bytes / 1073741824.0)
            "${gib(used)} of ${gib(total)} used (${(100.0 * used / total).roundToInt()}%) · ${gib(free)} free"
        } ?: "Unavailable"

        fun reportTo(state: JSONObject) {
            temperatureC?.let { state.put("temperatureC", it) }
            disk?.run {
                state.put("disk", JSONObject().put("total", total).put("used", used).put("free", free))
            }
        }
    }
}
