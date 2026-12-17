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
import android.graphics.drawable.Icon
import android.provider.Settings
import android.util.Log
import android.util.Size
import java.io.IOException
import kotlin.math.roundToInt

internal object PlayerBranding {
    const val DEVICE_PREFIX = "fluxo-"
    private const val DEVICE_NAME = "device_name"
    private const val TAG = "FluxoBranding"
    private const val HOME_SHORTCUT = "fluxo-player"

    fun canOfferHomeShortcut(activity: PlayerActivity): Boolean = runCatching {
        val shortcuts = activity.getSystemService(ShortcutManager::class.java)
        shortcuts != null && shortcuts.isRequestPinShortcutSupported &&
            shortcuts.pinnedShortcuts.none { it.id == HOME_SHORTCUT }
    }.getOrDefault(false)

    fun offerHomeShortcut(activity: PlayerActivity) {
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
            if (canOfferHomeShortcut(activity)) shortcuts.requestPinShortcut(shortcut, null)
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

    fun wallpaperSize(width: Int, height: Int, portrait: Boolean): Size {
        val ratio = minOf(width, height).coerceAtLeast(1).toDouble() / maxOf(width, height, 1)
        // Keep a full UHD canvas in either orientation, bounded to one 4K bitmap.
        val longSide = minOf(3840, kotlin.math.sqrt(3840.0 * 2160 / ratio).toInt())
        val shortSide = (longSide * ratio).roundToInt().coerceAtLeast(1)
        return if (portrait) Size(shortSide, longSide) else Size(longSide, shortSide)
    }

    fun logoWidth(width: Int, height: Int): Int =
        minOf(maxOf(width, height) / 3, width * 2 / 3, height * 2).coerceAtLeast(1)

    fun drawLogo(canvas: Canvas, logo: android.graphics.drawable.Drawable, width: Int, height: Int) {
        val w = logoWidth(width, height)
        val h = (w * logo.intrinsicHeight / logo.intrinsicWidth).coerceAtLeast(1)
        val left = (width - w) / 2
        val top = (height - h) / 2
        logo.setBounds(left, top, left + w, top + h)
        logo.draw(canvas)
    }

    fun installWallpaper(context: Context, size: Size) {
        val preferences = context.getSharedPreferences("office_branding", Context.MODE_PRIVATE)
        val wallpaper = context.getSystemService(WallpaperManager::class.java) ?: return
        if (!wallpaper.isWallpaperSupported || !wallpaper.isSetWallpaperAllowed) return
        val geometry = "uhd-v1/$size"
        if (preferences.getString("wallpaper_geometry", null) == geometry &&
            preferences.getInt("wallpaper_id", 0) == wallpaper.getWallpaperId(WallpaperManager.FLAG_SYSTEM)) return
        val logo = context.getDrawable(R.drawable.fluxo_logo) ?: return
        val bitmap = try {
            Bitmap.createBitmap(size.width, size.height, Bitmap.Config.ARGB_8888)
        } catch (_: OutOfMemoryError) {
            Log.w(TAG, "Insufficient memory for the system wallpaper")
            return
        }
        try {
            val canvas = Canvas(bitmap)
            canvas.drawColor(context.getColor(R.color.fluxo_petrol))
            drawLogo(canvas, logo, size.width, size.height)
            val id = wallpaper.setBitmap(bitmap, null, false, WallpaperManager.FLAG_SYSTEM)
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
