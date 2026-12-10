package systems.fluxo.player

import android.app.Activity
import android.content.res.Configuration
import android.os.Build
import android.view.Display
import android.webkit.WebView

internal data class DeviceProfile(
    val manufacturer: String,
    val model: String,
    val androidVersion: String,
    val androidApi: Int,
    val securityPatch: String,
    val playerVersion: String,
    val webViewPackage: String?,
    val webViewVersion: String?,
    val displayWidth: Int,
    val displayHeight: Int,
    val displayRefreshHz: Float,
    val television: Boolean,
) {
    companion object {
        fun read(activity: Activity): DeviceProfile {
            val mode = displayMode(activity)
            val webView = WebView.getCurrentWebViewPackage()
            val uiMode = activity.resources.configuration.uiMode and Configuration.UI_MODE_TYPE_MASK
            return DeviceProfile(
                manufacturer = Build.MANUFACTURER,
                model = Build.MODEL,
                androidVersion = Build.VERSION.RELEASE,
                androidApi = Build.VERSION.SDK_INT,
                securityPatch = Build.VERSION.SECURITY_PATCH,
                playerVersion = appVersion(activity),
                webViewPackage = webView?.packageName,
                webViewVersion = webView?.versionName,
                displayWidth = mode?.physicalWidth ?: 0,
                displayHeight = mode?.physicalHeight ?: 0,
                displayRefreshHz = mode?.refreshRate ?: 0f,
                television = uiMode == Configuration.UI_MODE_TYPE_TELEVISION,
            )
        }

        fun appVersion(activity: Activity): String =
            activity.packageManager.getPackageInfo(activity.packageName, 0).versionName.orEmpty()

        @Suppress("DEPRECATION")
        fun display(activity: Activity): Display? = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            activity.display
        } else {
            activity.windowManager.defaultDisplay
        }

        fun displayMode(activity: Activity): Display.Mode? = display(activity)?.mode
    }
}
