package systems.fluxo.player

import android.content.Context
import android.content.pm.PackageManager
import java.io.File
import java.security.MessageDigest
import kotlin.concurrent.thread

/** Check the current release signer and detect changes after first use of each version. */
internal object Integrity {
    private const val RELEASE = "ed9c7d44b24326bd3b98d8d0562b085a88e5639e745fbb897a6a520114392e96"
    @Volatile var state = "unverified"
        private set
    private var started = false

    @Synchronized
    fun start(context: Context) {
        if (started) return
        started = true
        thread(name = "PLAYER integrity", isDaemon = true) {
            state = try { inspect(context) } catch (_: Exception) { "unverified" }
        }
    }

    val label get() = when (state) {
        "changed" -> "Change detected"
        "unchanged" -> "Matches installed APK"
        else -> "Unverified"
    }

    @Suppress("DEPRECATION")
    private fun inspect(context: Context): String {
        val info = context.packageManager.getPackageInfo(context.packageName, PackageManager.GET_SIGNING_CERTIFICATES)
        val signer = info.signingInfo?.apkContentsSigners?.singleOrNull() ?: return "unverified"
        val digest = MessageDigest.getInstance("SHA-256")
        fun hex(bytes: ByteArray) = bytes.joinToString("") { "%02x".format(it) }
        if (hex(digest.digest(signer.toByteArray())) != RELEASE) return "changed"

        val app = context.applicationInfo
        val buffer = ByteArray(65536)
        for (path in listOf(app.sourceDir) + app.splitSourceDirs.orEmpty().sorted()) {
            File(path).inputStream().use { input ->
                while (true) {
                    val count = input.read(buffer)
                    if (count < 0) break
                    digest.update(buffer, 0, count)
                }
            }
        }
        val hash = hex(digest.digest())
        val prefs = context.getSharedPreferences("apk-integrity", Context.MODE_PRIVATE)
        val version = prefs.getLong("version", -1)
        if (version > info.longVersionCode) return "changed"
        if (version == info.longVersionCode) {
            return if (hash == prefs.getString("hash", null)) "unchanged" else "changed"
        }
        return if (prefs.edit().putLong("version", info.longVersionCode).putString("hash", hash).commit())
            "unchanged" else "unverified"
    }
}
