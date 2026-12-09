package systems.fluxo.player

import android.net.Network
import java.io.IOException
import java.net.Proxy
import java.net.URI
import java.net.UnknownHostException
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.SSLException

internal object ServerCertificateCheck {
    fun check(address: StartAddress, network: Network? = null, timeoutMillis: Int = 5_000): Int {
        val health = URI(address.url).resolve("/.well-known/fluxo-health").toURL()
        var connection: HttpsURLConnection? = null
        return try {
            connection = (network?.openConnection(health, Proxy.NO_PROXY) ?: health.openConnection()) as HttpsURLConnection
            connection.connectTimeout = timeoutMillis
            connection.readTimeout = timeoutMillis
            connection.instanceFollowRedirects = false
            connection.useCaches = false
            val isFluxo = connection.responseCode == HttpsURLConnection.HTTP_OK &&
                connection.inputStream.use { it.read() == 'o'.code && it.read() == 'k'.code && it.read() == -1 }
            if (isFluxo) R.string.cert_fluxo_ready else R.string.cert_tls_ready
        } catch (_: SSLException) {
            R.string.cert_tls_rejected
        } catch (_: UnknownHostException) {
            R.string.cert_dns_failed
        } catch (_: IOException) {
            R.string.cert_unreachable
        } finally {
            connection?.disconnect()
        }
    }
}
