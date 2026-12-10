package systems.fluxo.player

import android.Manifest
import android.app.Activity
import android.content.pm.PackageManager
import android.os.Handler
import android.provider.Settings
import android.view.Display
import android.view.Surface
import java.util.Locale

internal enum class OfficeRotation(val rotation: Int) {
    Zero(Surface.ROTATION_0),
    Ninety(Surface.ROTATION_90),
    OneEighty(Surface.ROTATION_180),
    TwoSeventy(Surface.ROTATION_270);

    fun label(mode: Display.Mode?): String {
        val naturalPortrait = mode != null && mode.physicalHeight > mode.physicalWidth
        val quarterTurn = this == Ninety || this == TwoSeventy
        val format = if (naturalPortrait != quarterTurn) "Hochformat" else "Querformat"
        return "$format · ${ordinal * 90}°"
    }
}

internal data class OfficeDisplayState(
    val rotation: OfficeRotation?,
    val activeMode: Display.Mode?,
    val modes: List<Display.Mode>,
    val selectedMode: String?,
    val hdrSupported: Boolean,
)

internal fun Display.Mode.officeKey(): String = "${physicalWidth}x${physicalHeight}:${refreshRate.toBits()}"

internal fun Display.Mode.officeResolution(): String = "$physicalWidth × $physicalHeight"

internal fun Display.Mode.officeRate(): String {
    val rate = String.format(Locale.GERMANY, "%.2f", refreshRate).trimEnd('0').trimEnd(',')
    return "$rate Hz"
}

internal fun Display.Mode.officeLabel(): String = "${officeResolution()} · ${officeRate()}"

internal class OfficeDisplayControls(
    private val activity: Activity,
    private val handler: Handler,
    private val settings: PlayerSettings,
    private val ownsDevice: () -> Boolean,
) {
    private var changingOutput = false
    private var settingRotation = false

    private val canRotate: Boolean
        get() = ownsDevice() && activity.checkSelfPermission(Manifest.permission.WRITE_SECURE_SETTINGS) ==
            PackageManager.PERMISSION_GRANTED

    @Suppress("DEPRECATION") // Older supported Android versions report HDR through the display.
    fun state(): OfficeDisplayState {
        val display = DeviceProfile.display(activity)
        val rotation = if (canRotate) OfficeRotation.entries.firstOrNull { it.rotation == display?.rotation }
            else null
        return OfficeDisplayState(rotation, display?.mode, modes(display),
            settings.preferredDisplayMode, display?.hdrCapabilities?.supportedHdrTypes?.isNotEmpty() == true)
    }

    fun rotate(value: String?, reply: (String?) -> Unit) {
        val target = OfficeRotation.entries.firstOrNull { it.rotation.toString() == value }
        if (!canRotate || target == null || settingRotation || changingOutput) {
            reply("Die Systemrotation ist gerade nicht verfügbar oder die Auswahl ist ungültig.")
            return
        }
        val resolver = activity.contentResolver
        val oldRotation = Settings.System.getString(resolver, Settings.System.USER_ROTATION)
        val oldAccelerometer = Settings.System.getString(resolver, Settings.System.ACCELEROMETER_ROTATION)
        fun restore() {
            runCatching { Settings.System.putString(resolver, Settings.System.USER_ROTATION, oldRotation) }
            runCatching { Settings.System.putString(resolver, Settings.System.ACCELEROMETER_ROTATION, oldAccelerometer) }
        }
        val written = runCatching {
            Settings.System.putInt(resolver, Settings.System.ACCELEROMETER_ROTATION, 0) &&
                Settings.System.putInt(resolver, Settings.System.USER_ROTATION, target.rotation)
        }.getOrDefault(false)
        if (!written) {
            restore()
            reply("Android hat die Änderung der Systemrotation abgelehnt.")
            return
        }
        settingRotation = true
        handler.postDelayed({
            settingRotation = false
            if (DeviceProfile.display(activity)?.rotation == target.rotation) {
                reply(null)
            } else {
                restore()
                reply("Die Box hat die gewünschte Drehung nicht angewendet. Die vorherige Ausrichtung wurde wiederhergestellt.")
            }
        }, 1200)
    }

    fun restoreOutput() {
        if (changingOutput) return
        val target = modes(DeviceProfile.display(activity)).firstOrNull { it.officeKey() == settings.preferredDisplayMode }
        requestMode(target?.modeId ?: 0)
    }

    fun applyOutput(key: String?, reply: (String?) -> Unit) {
        val target = modes(DeviceProfile.display(activity)).firstOrNull { it.officeKey() == key }
        if (settingRotation || changingOutput || (key != AUTO && target == null)) {
            reply("Dieser Ausgabemodus ist gerade nicht verfügbar.")
            return
        }
        if (key == AUTO) {
            requestMode(0)
            settings.preferredDisplayMode = null
            reply(null)
            return
        }
        changingOutput = true
        requestMode(target?.modeId ?: 0)
        handler.postDelayed({
            changingOutput = false
            if (DeviceProfile.displayMode(activity)?.officeKey() != key) {
                restoreOutput()
                reply("Android hat den gewählten Modus nicht übernommen. Die vorherige Einstellung ist wieder aktiv.")
            } else {
                settings.preferredDisplayMode = key
                reply(null)
            }
        }, 1800)
    }

    private fun requestMode(modeId: Int) {
        val attributes = activity.window.attributes
        if (attributes.preferredDisplayModeId == modeId) return
        attributes.preferredDisplayModeId = modeId
        activity.window.attributes = attributes
    }

    private fun modes(display: Display?): List<Display.Mode> =
        display?.supportedModes.orEmpty().distinctBy { it.officeKey() }
            .sortedWith(compareByDescending<Display.Mode> { it.physicalWidth }
                .thenByDescending { it.physicalHeight }.thenByDescending { it.refreshRate })

    companion object {
        const val AUTO = "auto"
    }
}
