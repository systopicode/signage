package systems.fluxo.player

import android.app.admin.DevicePolicyManager
import android.content.ContentProvider
import android.content.ContentValues
import android.content.Context
import android.database.Cursor
import android.net.Uri
import android.os.Binder
import android.os.Bundle
import android.util.AtomicFile
import android.util.Base64
import org.json.JSONObject
import java.net.URI
import java.io.ByteArrayInputStream
import java.io.File
import java.security.KeyStore
import javax.net.ssl.KeyManagerFactory
import javax.net.ssl.SSLContext

internal class PlayerOfficeProfile(
    val address: String,
    val accessCode: String,
    val tls: SSLContext,
    val server: StartAddress?,
    val siteName: String,
    val caHash: String,
    val r1Button: Boolean,
) {
    fun playbackAddress(settings: PlayerSettings): StartAddress? {
        val localServer = server ?: return null
        val playbackOrigin = StartAddress.parse("https://" + URI(localServer.url).host + "/") ?: return null
        return playbackOrigin.cmsPlayerAddress(settings.managedPlaybackKey())
    }

    companion object {
        const val PORT = 8765

        private fun file(context: Context) = AtomicFile(File(context.filesDir, "office-profile.json"))

        fun installed(context: Context) = file(context).baseFile.isFile

        fun revision(context: Context): Long = file(context).baseFile.lastModified()

        fun read(context: Context): PlayerOfficeProfile? =
            if (installed(context)) parse(file(context).readFully()) else null

        fun install(context: Context, data: ByteArray) {
            parse(data)
            val target = file(context)
            val out = target.startWrite()
            try {
                out.write(data)
                target.finishWrite(out)
            } catch (error: Exception) {
                target.failWrite(out)
                throw error
            }
        }

        private fun parse(data: ByteArray): PlayerOfficeProfile {
            require(data.size in 1..16000)
            val profile = JSONObject(data.toString(Charsets.UTF_8))
            val address = profile.getString("address")
            val octets = address.split('.')
            require(octets.size == 4 && octets.all { part ->
                part.toIntOrNull()?.let { it in 0..255 && it.toString() == part } == true
            })
            require(octets[0] != "0" && octets[0] != "127" && octets[0].toInt() < 224)
            val code = profile.getString("code")
            require(code.matches(Regex("[A-Za-z0-9_-]{32,64}")))
            val password = profile.getString("password").toCharArray()
            try {
                val store = KeyStore.getInstance("PKCS12")
                store.load(ByteArrayInputStream(Base64.decode(profile.getString("keystore"), Base64.NO_WRAP)), password)
                val keys = KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm())
                keys.init(store, password)
                val tls = SSLContext.getInstance("TLS")
                tls.init(keys.keyManagers, null, null)
                val server = StartAddress.parse(profile.optString("server"))
                val name = profile.optString("siteName")
                val hash = profile.optString("caHash")
                if (hash.isNotEmpty()) require(name.matches(Regex("fluxo-[0-9]{4}")) &&
                    hash.matches(Regex("[0-9a-f]{64}")) && server != null)
                return PlayerOfficeProfile(address, code, tls, server, name, hash, profile.optBoolean("r1Button"))
            } finally {
                password.fill('\u0000')
            }
        }
    }
}

/** An authorized ADB operator provisions this already managed box. */
class PlayerOfficeSetup : ContentProvider() {
    override fun onCreate() = true

    override fun call(method: String, arg: String?, extras: Bundle?): Bundle {
        val app = checkNotNull(context)
        val policy = app.getSystemService(DevicePolicyManager::class.java)
        if (Binder.getCallingUid() != 2000 || policy?.isDeviceOwnerApp(app.packageName) != true) {
            throw SecurityException("Office setup requires authorized ADB and Device Owner")
        }
        require(method == "install" && arg != null && arg.length <= 22000)
        return Bundle().apply {
            putBoolean("installed", runCatching {
                PlayerOfficeProfile.install(app, Base64.decode(arg, Base64.NO_WRAP))
            }.isSuccess)
        }
    }

    override fun query(uri: Uri, projection: Array<out String>?, selection: String?,
                       selectionArgs: Array<out String>?, sortOrder: String?): Cursor? = null
    override fun getType(uri: Uri): String? = null
    override fun insert(uri: Uri, values: ContentValues?): Uri? = null
    override fun update(uri: Uri, values: ContentValues?, selection: String?, selectionArgs: Array<out String>?) = 0
    override fun delete(uri: Uri, selection: String?, selectionArgs: Array<out String>?) = 0
}
