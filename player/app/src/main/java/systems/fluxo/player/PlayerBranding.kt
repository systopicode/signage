package systems.fluxo.player

import android.Manifest
import android.app.WallpaperManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ShortcutInfo
import android.content.pm.ShortcutManager
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Rect
import android.graphics.drawable.Icon
import android.provider.Settings
import android.util.Log
import android.util.Size
import android.view.Display
import java.io.IOException
import kotlin.math.roundToInt

internal object PlayerBranding {
    const val DEVICE_PREFIX = "fluxo-"
    private const val DEVICE_NAME = "device_name"
    private const val TAG = "FluxoBranding"
    private const val HOME_SHORTCUT = "fluxo-player"

    fun offerHomeShortcut(activity: PlayerActivity) {
        val preferences = activity.getSharedPreferences("office_branding", Context.MODE_PRIVATE)
        if (preferences.getBoolean("home_shortcut_requested", false)) return
        val shortcuts = activity.getSystemService(ShortcutManager::class.java) ?: return
        if (!shortcuts.isRequestPinShortcutSupported) return

        val launch = Intent(Intent.ACTION_MAIN, null, activity, PlayerActivity::class.java)
            .addCategory(Intent.CATEGORY_LAUNCHER)
        val shortcut = ShortcutInfo.Builder(activity, HOME_SHORTCUT)
            .setShortLabel(activity.getString(R.string.app_name))
            .setIcon(Icon.createWithResource(activity, R.mipmap.fluxo_icon))
            .setIntent(launch)
            .build()
        try {
            if (shortcuts.pinnedShortcuts.any { it.id == HOME_SHORTCUT } ||
                shortcuts.requestPinShortcut(shortcut, null)) {
                preferences.edit().putBoolean("home_shortcut_requested", true).apply()
            }
        } catch (unavailable: IllegalStateException) {
            Log.w(TAG, "Launcher shortcut requires an unlocked foreground activity", unavailable)
        }
    }

    fun setDeviceName(context: Context, id: String?) {
        if (context.checkSelfPermission(Manifest.permission.WRITE_SECURE_SETTINGS) != PackageManager.PERMISSION_GRANTED) return
        val name = if (id == null) context.getString(R.string.app_name) else DEVICE_PREFIX + id
        try {
            val resolver = context.contentResolver
            if (Settings.Global.getString(resolver, DEVICE_NAME) != name &&
                !Settings.Global.putString(resolver, DEVICE_NAME, name)) {
                Log.w(TAG, "Android rejected the configured device name")
            }
        } catch (rejected: SecurityException) {
            Log.w(TAG, "Android rejected the configured device name", rejected)
        }
    }

    fun wallpaperSize(mode: Display.Mode?, portrait: Boolean): Size {
        val width = mode?.physicalWidth ?: 1920
        val height = mode?.physicalHeight ?: 1080
        val longSide = maxOf(width, height)
        val shortSide = (minOf(width, height) * (1920f / longSide)).roundToInt().coerceAtLeast(1)
        return if (portrait) Size(shortSide, 1920) else Size(1920, shortSide)
    }

    fun installWallpaper(context: Context, size: Size) {
        val preferences = context.getSharedPreferences("office_branding", Context.MODE_PRIVATE)
        val wallpaper = context.getSystemService(WallpaperManager::class.java) ?: return
        if (!wallpaper.isWallpaperSupported || !wallpaper.isSetWallpaperAllowed) return
        val wallpaperWidth = maxOf(size.width, wallpaper.desiredMinimumWidth.coerceAtMost(3840))
        val wallpaperHeight = maxOf(size.height, wallpaper.desiredMinimumHeight.coerceAtMost(2160))
        val geometry = "$size/$wallpaperWidth/$wallpaperHeight"
        if (preferences.getString("wallpaper_geometry", null) == geometry &&
            preferences.getInt("wallpaper_id", 0) == wallpaper.getWallpaperId(WallpaperManager.FLAG_SYSTEM)) return
        val logo = context.getDrawable(R.drawable.fluxo_logo) ?: return
        val bitmap = Bitmap.createBitmap(wallpaperWidth, wallpaperHeight, Bitmap.Config.ARGB_8888)
        try {
            val canvas = Canvas(bitmap)
            canvas.drawColor(context.getColor(R.color.fluxo_petrol))
            val width = (size.width / 3).coerceAtLeast(1)
            val height = (width * logo.intrinsicHeight / logo.intrinsicWidth).coerceAtLeast(1)
            val left = (bitmap.width - width) / 2
            val top = (bitmap.height - height) / 2
            logo.setBounds(left, top, left + width, top + height)
            logo.draw(canvas)
            val cropLeft = (wallpaperWidth - size.width) / 2
            val cropTop = (wallpaperHeight - size.height) / 2
            val crop = Rect(cropLeft, cropTop, cropLeft + size.width, cropTop + size.height)
            val id = wallpaper.setBitmap(bitmap, crop, false, WallpaperManager.FLAG_SYSTEM)
            if (id != 0) {
                preferences.edit().putString("wallpaper_geometry", geometry).putInt("wallpaper_id", id).apply()
            }
        } catch (rejected: SecurityException) {
            Log.w(TAG, "Android rejected the requested wallpaper", rejected)
        } catch (unavailable: IOException) {
            Log.w(TAG, "Android could not install the wallpaper", unavailable)
        } finally {
            bitmap.recycle()
        }
    }
}
