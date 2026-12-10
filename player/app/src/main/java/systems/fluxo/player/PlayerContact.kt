package systems.fluxo.player

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.os.Handler
import android.view.Display
import java.io.IOException
import java.net.Inet4Address
import java.net.Proxy
import java.net.URI
import java.util.concurrent.Executors
import java.util.concurrent.Future
import javax.net.ssl.HttpsURLConnection
import kotlin.math.roundToInt

internal class PlayerContact(
    context: Context,
    private val main: Handler,
    private val displayMode: () -> Display.Mode?,
) {
    private val connectivity = context.getSystemService(ConnectivityManager::class.java)
    private val worker = Executors.newSingleThreadExecutor()
    @Volatile
    private var endpoint: URI? = null
    private var pending: Future<*>? = null
    private val send = object : Runnable {
        override fun run() {
            val contact = endpoint ?: return
            if (pending?.isDone != false) {
                val mode = displayMode()?.let {
                    if (it.physicalWidth in 1..16384 && it.physicalHeight in 1..16384 &&
                        it.refreshRate.isFinite() && it.refreshRate in 1f..1000f) {
                        "${it.physicalWidth}x${it.physicalHeight}@${(it.refreshRate * 1000).roundToInt()}"
                    } else null
                }
                pending = worker.submit { report(contact, mode) }
            }
            main.postDelayed(this, 30_000)
        }
    }

    fun update(id: String?, address: StartAddress?) {
        val next = if (id?.matches(Regex("[0-9]{4}")) == true && address != null) {
            URI(address.url).resolve("/.well-known/fluxo-player-contact/$id")
        } else null
        if (endpoint == next) return
        endpoint = next
        main.removeCallbacks(send)
        pending?.cancel(true)
        pending = null
        if (next != null) main.post(send)
    }

    fun close() {
        update(null, null)
        worker.shutdownNow()
    }

    @Suppress("DEPRECATION") // Take a fresh snapshot so isolated LANs work alongside Wi-Fi.
    private fun report(contact: URI, mode: String?) {
        val manager = connectivity ?: return
        for (network in manager.allNetworks) {
            if (endpoint != contact || Thread.currentThread().isInterrupted) return
            val capabilities = manager.getNetworkCapabilities(network) ?: continue
            if (!capabilities.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET) &&
                !capabilities.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) continue
            val link = manager.getLinkProperties(network) ?: continue
            var connection: HttpsURLConnection? = null
            try {
                val addresses = network.getAllByName(contact.host)
                val direct = addresses.isNotEmpty() && addresses.all { address ->
                    address is Inet4Address && !address.isLoopbackAddress && !address.isAnyLocalAddress &&
                        link.routes.any { !it.isDefaultRoute && it.gateway?.isAnyLocalAddress != false && it.matches(address) }
                }
                if (!direct) continue
                val includeMode = contactSupportsDisplay(network, contact) ?: continue
                if (endpoint != contact || Thread.currentThread().isInterrupted) return
                val target = if (includeMode && mode != null) URI("$contact?display=$mode") else contact
                connection = open(network, target)
                connection.requestMethod = "POST"
                connection.setRequestProperty("X-Fluxo-Player-Contact", "1")
                if (connection.responseCode == HttpsURLConnection.HTTP_NO_CONTENT) return
            } catch (_: IOException) {
                // Retry on the next interval while the app remains in the foreground.
            } finally {
                connection?.disconnect()
            }
        }
    }

    private fun contactSupportsDisplay(network: Network, contact: URI): Boolean? {
        val probe = open(network, contact.resolve("/.well-known/fluxo-health"))
        return try {
            if (probe.responseCode == HttpsURLConnection.HTTP_OK &&
                probe.getHeaderField("X-Fluxo-Player-Contact") == "1") {
                probe.getHeaderField("X-Fluxo-Player-Display") == "1"
            } else null
        } finally {
            probe.disconnect()
        }
    }

    private fun open(network: Network, address: URI) =
        (network.openConnection(address.toURL(), Proxy.NO_PROXY) as HttpsURLConnection).apply {
            connectTimeout = 2_000
            readTimeout = 2_000
            instanceFollowRedirects = false
            useCaches = false
        }
}
