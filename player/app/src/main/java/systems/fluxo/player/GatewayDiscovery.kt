package systems.fluxo.player

import android.content.Context
import android.net.ConnectivityManager
import android.net.LinkProperties
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.os.Build
import android.os.Handler
import java.io.IOException
import java.net.Inet4Address
import java.text.Normalizer
import java.util.Locale
import java.util.concurrent.Executors
import java.util.concurrent.Future

internal class GatewayDiscovery(context: Context, private val main: Handler) {
    private val connectivity = context.getSystemService(ConnectivityManager::class.java)
    private val worker = Executors.newSingleThreadExecutor()
    private var listener: ConnectivityManager.NetworkCallback? = null
    private var search: Future<*>? = null
    private var generation = 0

    fun start(onAddress: (StartAddress?) -> Unit) {
        val manager = connectivity ?: return
        if (listener != null) return
        val callback = object : ConnectivityManager.NetworkCallback() {
            private val links = mutableMapOf<Network, LinkProperties>()

            override fun onLinkPropertiesChanged(network: Network, properties: LinkProperties) {
                if (links.put(network, properties) != properties) refresh()
            }

            override fun onLost(network: Network) {
                if (listener === this && links.remove(network) != null) {
                    onAddress(null)
                    refresh()
                }
            }

            private fun refresh() {
                if (listener !== this) return
                search?.cancel(true)
                val ticket = ++generation
                val snapshot = links.entries.map { it.key to it.value }.sortedByDescending { (network, _) ->
                    manager.getNetworkCapabilities(network)?.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET) == true
                }
                search = worker.submit {
                    val match = snapshot.firstNotNullOfOrNull { (network, properties) -> find(network, properties) }
                    main.post { if (ticket == generation) onAddress(match) }
                }
            }
        }
        val request = NetworkRequest.Builder()
            .addTransportType(NetworkCapabilities.TRANSPORT_ETHERNET)
            .addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
            .build()
        manager.registerNetworkCallback(request, callback, main)
        listener = callback
        onAddress(null)
    }

    fun stop() {
        generation++
        search?.cancel(true)
        search = null
        listener?.let { connectivity?.unregisterNetworkCallback(it) }
        listener = null
    }

    fun close() {
        stop()
        worker.shutdownNow()
    }

    private fun find(network: Network, link: LinkProperties): StartAddress? {
        fun onLink(address: Inet4Address): Boolean = !address.isLoopbackAddress && !address.isAnyLocalAddress &&
            link.routes.any { it.gateway?.isAnyLocalAddress != false && it.matches(address) }

        val dns = link.dnsServers.filterIsInstance<Inet4Address>().filter(::onLink).take(2)
        val dhcp = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) link.dhcpServerAddress else null
        val candidates = (listOfNotNull(dhcp) + dns + link.routes.filter { it.isDefaultRoute }
            .mapNotNull { it.gateway as? Inet4Address }).distinct().filter(::onLink).take(3)
        for (ip in candidates) {
            if (Thread.currentThread().isInterrupted) return null
            val hostname = (listOf(ip) + dns).distinct().take(2).firstNotNullOfOrNull { resolver ->
                ReverseDns.fluxoLocalHostname(network, resolver, ip)
            } ?: continue
            val address = StartAddress.parse("https://$hostname/") ?: continue
            try {
                if (ip in network.getAllByName(hostname) &&
                    ServerCertificateCheck.check(address, network, 1_500) == R.string.cert_fluxo_ready) return address
            } catch (_: IOException) {
                // This lease or its DNS record may have expired while the check was running.
            }
        }
        return null
    }
}

private val combiningMarks = Regex("\\p{M}+")
private val pathSeparators = Regex("[^a-z0-9]+")

internal fun discoveredStartUrl(server: StartAddress, label: String): String {
    val transliterated = label.lowercase(Locale.ROOT)
        .replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    val slug = Normalizer.normalize(transliterated, Normalizer.Form.NFKD)
        .replace(combiningMarks, "").replace(pathSeparators, "-").trim('-')
    return if (slug.isEmpty()) server.url else "${server.url}$slug/"
}
