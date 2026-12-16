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
    var address: String,
    val accessCode: String,
    val tls: SSLContext,
    val server: StartAddress?,
    val siteName: String,
    val caHash: String,
    val r1Button: Boolean,
    private val playerFingerprint: String,
) {
    @Volatile var assignedAddress: String? = null
        private set

    fun connectionCode(device: String, poll: String? = null, check: Boolean = false): String? = runCatching {
        require(device.matches(Regex("[0-9]{4}")))
        val host = URI(requireNotNull(server).url).host
        val endpoint = URI("https", host, "/.well-known/fluxo-enroll", null).toURL()
        val connection = endpoint.openConnection(java.net.Proxy.NO_PROXY) as javax.net.ssl.HttpsURLConnection
        try {
            connection.sslSocketFactory = tls.socketFactory
            connection.instanceFollowRedirects = false
            connection.connectTimeout = 4000
            connection.readTimeout = 4000
            connection.useCaches = false
            connection.requestMethod = "POST"
            connection.doOutput = true
            connection.setRequestProperty("Content-Type", "application/json")
            connection.setRequestProperty("X-Fluxo-Enroll", "1")
            val payload = JSONObject().put("device", device).put("fingerprint", playerFingerprint)
                .apply { if (poll != null) put("poll", poll)
                    if (check || poll != null) put("check", true) }.toString().encodeToByteArray()
            connection.setFixedLengthStreamingMode(payload.size)
            connection.outputStream.use { it.write(payload) }
            require(connection.responseCode == 200)
            val body = connection.inputStream.bufferedReader().use { reader ->
                val data = StringBuilder()
                while (data.length < 256) {
                    val value = reader.read()
                    if (value == -1) break
                    data.append(value.toChar())
                }
                require(data.length < 256)
                data.toString()
            }
            if (check) return@runCatching "paired".takeIf { JSONObject(body).optBoolean("ok") }
            if (poll != null) {
                val reply = JSONObject(body)
                if (reply.optBoolean("assigned")) {
                    val local = reply.getString("address")
                    require(local.split('.').let { parts -> parts.size == 4 && parts.all {
                        part -> part.toIntOrNull()?.let { it in 0..255 && it.toString() == part } == true
                    } })
                    val ip = java.net.InetAddress.getByName(local)
                    require(!ip.isLoopbackAddress && !ip.isAnyLocalAddress &&
                        java.net.NetworkInterface.getByInetAddress(ip) != null)
                    assignedAddress = local
                    return@runCatching "assigned"
                }
                return@runCatching "start".takeIf { reply.optBoolean("start") }
            }
            JSONObject(body).getString("code").takeIf { it.matches(Regex("[0-9]{8}")) }
        } finally {
            connection.disconnect()
        }
    }.getOrNull()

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
                val siteCa = profile.optString("siteCa")
                val trust = if (siteCa.isEmpty()) null else {
                    val der = Base64.decode(siteCa, Base64.NO_WRAP)
                    val digest = java.security.MessageDigest.getInstance("SHA-256").digest(der)
                        .joinToString("") { "%02x".format(it.toInt() and 255) }
                    require(digest == profile.getString("caHash"))
                    val ca = java.security.cert.CertificateFactory.getInstance("X.509")
                        .generateCertificate(ByteArrayInputStream(der)) as java.security.cert.X509Certificate
                    require(ca.basicConstraints >= 0)
                    val roots = KeyStore.getInstance(KeyStore.getDefaultType()).apply {
                        load(null, null)
                        setCertificateEntry("site", ca)
                    }
                    javax.net.ssl.TrustManagerFactory.getInstance(
                        javax.net.ssl.TrustManagerFactory.getDefaultAlgorithm()).apply { init(roots) }.trustManagers
                }
                tls.init(keys.keyManagers, trust, null)
                val server = StartAddress.parse(profile.optString("server"))
                val name = profile.optString("siteName")
                val hash = profile.optString("caHash")
                if (hash.isNotEmpty()) require(name.matches(Regex("fluxo-[0-9]{4}")) &&
                    hash.matches(Regex("[0-9a-f]{64}")) && server != null)
                val leaf = store.getCertificate(store.aliases().toList().single { store.isKeyEntry(it) })
                val fingerprint = java.security.MessageDigest.getInstance("SHA-256").digest(leaf.encoded)
                    .joinToString("") { "%02x".format(it.toInt() and 255) }
                return PlayerOfficeProfile(address, code, tls, server, name, hash, profile.optBoolean("r1Button"), fingerprint)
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
        if (method == "provision-admin") {
            require(arg != null && arg.matches(Regex("[a-f0-9]{96}")))
            fun encode(raw: String) = Base64.encodeToString(raw.chunked(2).map { it.toInt(16).toByte() }.toByteArray(), Base64.NO_WRAP)
            val verifier = PinCredential(encode(arg.take(32)), encode(arg.drop(32)))
            return Bundle().apply { putBoolean("provisioned", PlayerSettings(app).provisionAdmin(verifier)) }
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
