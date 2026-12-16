package systems.fluxo.player

import org.json.JSONObject
import java.net.URI
import javax.net.ssl.HttpsURLConnection

/** Load a single order from the already paired, TLS-verified server. */
internal class SiteMaintenance(private val server: StartAddress?, private val settings: PlayerSettings) {
    val available: Boolean get() = server != null && settings.deviceId != null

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
                val data = connection.inputStream.bufferedReader().use { reader ->
                    val buffer = CharArray(2049)
                    var length = 0
                    while (length < buffer.size) {
                        val read = reader.read(buffer, length, buffer.size - length)
                        if (read < 0) break
                        length += read
                    }
                    if (length == buffer.size) return null
                    JSONObject(String(buffer, 0, length))
                }
                val expires = data.getLong("expires")
                val now = System.currentTimeMillis() / 1000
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
