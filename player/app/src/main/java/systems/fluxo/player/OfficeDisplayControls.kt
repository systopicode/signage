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
        val format = if (naturalPortrait != quarterTurn) "Portrait" else "Landscape"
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
    val rate = String.format(Locale.ROOT, "%.2f", refreshRate).trimEnd('0').trimEnd('.')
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
            reply("System rotation is unavailable or the selection is invalid.")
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
            reply("Android refused the rotation change.")
            return
        }
        settingRotation = true
        handler.postDelayed({
            settingRotation = false
            if (DeviceProfile.display(activity)?.rotation == target.rotation) {
                reply(null)
            } else {
                restore()
                reply("The device did not apply the rotation. The previous orientation was restored.")
            }
        }, 1200)
    }

    fun restoreOutput() {
        if (changingOutput) return
        val target = modes(DeviceProfile.display(activity)).firstOrNull { it.officeKey() == settings.preferredDisplayMode }
        requestMode(target?.modeId ?: 0)
    }

    fun apply(key: String?, rotation: String?, reply: (String?) -> Unit) {
        val selected = if (rotation == null) null else OfficeRotation.entries.firstOrNull {
            it.rotation.toString() == rotation
        }
        if (rotation != null && (!canRotate || selected == null)) {
            reply("System rotation is unavailable or the selection is invalid.")
            return
        }
        applyOutput(key) { error ->
            if (error != null || selected == null || DeviceProfile.display(activity)?.rotation == selected.rotation) {
                reply(error)
            } else rotate(rotation) { rotationError ->
                reply(rotationError?.let { "Output mode saved. $it" })
            }
        }
    }

    fun applyOutput(key: String?, reply: (String?) -> Unit) {
        val target = modes(DeviceProfile.display(activity)).firstOrNull { it.officeKey() == key }
        if (settingRotation || changingOutput || (key != AUTO && target == null)) {
            reply("This output mode is unavailable.")
            return
        }
        if (key == AUTO) {
            requestMode(0)
            settings.preferredDisplayMode = null
            reply(null)
            return
        }
        if (settings.preferredDisplayMode == key && DeviceProfile.displayMode(activity)?.officeKey() == key) {
            reply(null)
            return
        }
        changingOutput = true
        requestMode(target?.modeId ?: 0)
        handler.postDelayed({
            changingOutput = false
            if (DeviceProfile.displayMode(activity)?.officeKey() != key) {
                restoreOutput()
                reply("Android did not apply the selected mode. The previous setting was restored.")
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
