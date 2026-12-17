package systems.fluxo.player

import org.json.JSONObject
import java.net.URI
import javax.net.ssl.HttpsURLConnection

// Android 9–12 do not expose Ed25519 through the platform Signature API.
internal fun verifyProjectOrder(publicKey: ByteArray, signature: ByteArray, payload: ByteArray) {
    com.google.crypto.tink.subtle.Ed25519Verify(publicKey)
        .verify(signature, "fluxo-approval-v1\n".encodeToByteArray() + payload)
}

/** Load a single order from the already paired, TLS-verified server. */
internal class SiteMaintenance(private val server: StartAddress?, private val settings: PlayerSettings, private val profile: PlayerOfficeProfile) {
    val projectFingerprint: String by lazy {
        val key = BuildConfig.APPROVAL_KEY
        if (!key.matches(Regex("[a-f0-9]{64}")) || key.all { it == '0' }) "missing"
        else java.security.MessageDigest.getInstance("SHA-256")
            .digest(key.chunked(2).map { it.toInt(16).toByte() }.toByteArray())
            .joinToString("") { "%02x".format(it.toInt() and 255) }
    }
    val available: Boolean get() = server != null && settings.deviceId != null && projectFingerprint != "missing"

    fun claim(ticket: String): JSONObject? {
        val host = server?.let { URI(it.url).host } ?: return null
        val device = settings.deviceId ?: return null
        if (!ticket.matches(Regex("[0-9a-f]{64}"))) return null
        val endpoint = URI("https", null, host, -1, "/.well-known/fluxo-maintenance/$ticket", null, null)
        return runCatching {
            val connection = endpoint.toURL().openConnection() as HttpsURLConnection
            try {
                connection.instanceFollowRedirects = false
                connection.connectTimeout = 2400
                connection.readTimeout = 2400
                connection.useCaches = false
                if (connection.responseCode != HttpsURLConnection.HTTP_OK) return null
                val envelope = connection.inputStream.bufferedReader().use { reader ->
                    val buffer = CharArray(4097)
                    var length = 0
                    while (length < buffer.size) {
                        val read = reader.read(buffer, length, buffer.size - length)
                        if (read < 0) break
                        length += read
                    }
                    if (length == buffer.size) return null
                    JSONObject(String(buffer, 0, length))
                }
                val key = BuildConfig.APPROVAL_KEY
                if (key.isEmpty()) return null
                val payload = java.util.Base64.getDecoder().decode(envelope.getString("payload"))
                val proof = envelope.getString("approval")
                if (!proof.matches(Regex("[a-f0-9]{128}"))) return null
                fun bytes(hex: String) = hex.chunked(2).map { it.toInt(16).toByte() }.toByteArray()
                verifyProjectOrder(bytes(key), bytes(proof), payload)
                val data = JSONObject(String(payload, Charsets.UTF_8))
                val player = (settings.startAddress ?: profile.playbackAddress(settings))?.cmsPlayerKey() ?: return null
                val target = java.security.MessageDigest.getInstance("SHA-256").digest(player.encodeToByteArray())
                    .joinToString("") { "%02x".format(it.toInt() and 255) }
                if (data.getString("purpose") != "signage.maintenance" || data.getString("target") != target ||
                    data.getLong("actor") <= 0) return null
                val expires = data.getLong("expires")
                val now = System.currentTimeMillis() / 1000
                val issued = data.getLong("issued")
                if (issued > now + 5 || expires <= issued || expires > issued + 40) return null
                val identifier = Regex("[0-9a-f]{32}")
                if (data.getLong("server") <= 0 || !identifier.matches(data.getString("grant")) ||
                    !identifier.matches(data.getString("id")) || data.optJSONObject("parameters") == null) return null
                if (data.getString("device") != device || expires <= now || expires > now + 40) return null
                if (data.getString("action") !in ACTIONS || !settings.consumeSiteOrder(data.getString("id"), expires)) return null
                data
            } finally {
                connection.disconnect()
            }
        }.getOrNull()
    }

    companion object {
        private val ACTIONS = setOf("screenshot", "startDemo", "endDemo", "display", "scrollOn", "scrollOff", "reload", "play", "label")
    }
}
