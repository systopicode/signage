package systems.fluxo.player

import android.app.admin.DevicePolicyManager
import android.content.ComponentName
import android.content.Context
import android.hardware.usb.UsbConstants
import android.hardware.usb.UsbManager
import android.os.Build
import android.os.storage.StorageManager
import java.io.File
import java.net.Proxy
import java.net.URI
import java.security.KeyStore
import java.security.MessageDigest
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate
import java.util.Base64
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManagerFactory

/** Only the authenticated office profile supplies the expected identity. */
internal class SiteCertificate(private val context: Context, private val profile: PlayerOfficeProfile) {
    private val host = profile.server?.let { URI(it.url).host }.orEmpty()
    val filename = profile.siteName + "-ca.crt"
    // Only the import release carries this resource. A generic or embedded-CA
    // APK must never change the Android user's trust store.
    val available = host.isNotEmpty() && profile.caHash.isNotEmpty() && runCatching {
        context.assets.open("site-import.txt").bufferedReader(Charsets.US_ASCII).use {
            it.readText() == "${host.lowercase()} ${profile.caHash}"
        }
    }.getOrDefault(false)
    @Volatile var buttonReady = false
    @Volatile var result = ""
        private set

    private fun probe(ca: X509Certificate): Boolean {
        val store = KeyStore.getInstance(KeyStore.getDefaultType()).apply {
            load(null, null)
            setCertificateEntry("site", ca)
        }
        val trust = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm()).apply { init(store) }
        val tls = SSLContext.getInstance("TLS").apply { init(null, trust.trustManagers, null) }
        val url = URI("https", host, "/.well-known/fluxo-health", null).toURL()
        val connection = url.openConnection(Proxy.NO_PROXY) as HttpsURLConnection
        return try {
            connection.sslSocketFactory = tls.socketFactory
            connection.connectTimeout = 4000
            connection.readTimeout = 4000
            connection.instanceFollowRedirects = false
            connection.useCaches = false
            connection.responseCode == 200 && connection.inputStream.use {
                it.read() == 'o'.code && it.read() == 'k'.code && it.read() == -1
            }
        } finally { connection.disconnect() }
    }

    private fun install(data: ByteArray): String? {
        if (!available || data.size !in 1..4096) return "Check the office profile and certificate size."
        val ca = try {
            val der = if (data.first().toInt() == 0x30) data else {
                val pem = data.toString(Charsets.US_ASCII).trim()
                val encoded = Regex("""-----BEGIN CERTIFICATE-----\s+([A-Za-z0-9+/=\s]+)-----END CERTIFICATE-----""")
                    .matchEntire(pem)?.groupValues?.get(1) ?: error("Expected one public CA")
                Base64.getDecoder().decode(encoded.filterNot { it.isWhitespace() })
            }
            val cert = CertificateFactory.getInstance("X.509").generateCertificate(der.inputStream()) as X509Certificate
            require(cert.encoded.contentEquals(der))
            val hash = MessageDigest.getInstance("SHA-256").digest(cert.encoded).joinToString("") { "%02x".format(it) }
            require(hash == profile.caHash && cert.basicConstraints >= 0 && cert.keyUsage?.getOrNull(5) != false)
            cert.checkValidity()
            cert.verify(cert.publicKey)
            cert
        } catch (_: Exception) { return "Invalid or unapproved site CA. Check the device clock and SHA-256." }
        if (!runCatching { probe(ca) }.getOrDefault(false)) return "Could not verify the configured SERVER over HTTPS."
        val manager = context.getSystemService(DevicePolicyManager::class.java)
            ?: return "Device management is unavailable."
        if (!manager.isDeviceOwnerApp(context.packageName)) return "Managed Player required."
        val admin = ComponentName(context, FluxoDeviceAdmin::class.java)
        val server = StartAddress.parse("https://$host/") ?: return "Check the site address."
        if (Thread.currentThread().isInterrupted || PlayerOfficeProfile.read(context)?.caHash != profile.caHash)
            return "The site profile changed. Retry with the new profile."
        val existing = manager.hasCaCertInstalled(admin, ca.encoded)
        if (!existing && !manager.installCaCert(admin, ca.encoded)) return "Android refused the site CA."
        val usable = runCatching { ServerCertificateCheck.check(server) == R.string.cert_fluxo_ready }.getOrDefault(false)
        if (!usable) {
            if (!existing) manager.uninstallCaCert(admin, ca.encoded)
            return "Android playback could not verify this site. Check the site build and network."
        }
        return null
    }

    @Synchronized
    fun accept(read: () -> ByteArray): String? {
        val error = try { install(read()) } catch (_: Exception) { "Cannot read or install the certificate. Check permissions or use the web upload." }
        result = error ?: "Site certificate verified. HTTPS is ready."
        return error
    }

    fun upload(encoded: String) = accept { Base64.getDecoder().decode(encoded) }

    // Only the commissioned PLAYER ADC line. No keyboard shortcuts or long-press action.
    fun watch(notify: (String) -> Unit): Thread? {
        if (!available || !profile.r1Button || Build.VERSION.SDK_INT < 30) return null
        return kotlin.concurrent.thread(name = "PLAYER CERT", isDaemon = true) {
            try {
                val adc = File("/sys/bus/iio/devices").listFiles()?.filter {
                    it.name.startsWith("iio:device") && runCatching {
                        File(it, "name").readText().contains("saradc", ignoreCase = true)
                    }.getOrDefault(false)
                }?.singleOrNull() ?: return@thread
                val input = File(adc, "in_voltage1_raw")
                var idle = false
                var pressed = 0L
                while (!Thread.currentThread().isInterrupted) {
                    val raw = input.readText().trim().toInt()
                    val now = android.os.SystemClock.elapsedRealtime()
                    buttonReady = true
                    if (raw in 3500..4095) {
                        if (pressed != 0L && now - pressed in 100..1500) usb()?.let(notify)
                        idle = true
                        pressed = 0L
                    } else if (raw in 0..100 && idle) {
                        pressed = now
                        idle = false
                    } else if (raw !in 0..100) {
                        idle = false
                        pressed = 0L
                    }
                    Thread.sleep(100)
                }
            } catch (_: Exception) {
                // A stock Android image may deny sysfs access. The web upload stays available.
            } finally { buttonReady = false }
        }
    }

    private fun usb(): String? {
        if (Build.VERSION.SDK_INT < 30) return "Use the certificate upload in Player Config."
        val usb = context.getSystemService(UsbManager::class.java) ?: return null
        if (usb.deviceList.values.count { device ->
            device.deviceClass == UsbConstants.USB_CLASS_MASS_STORAGE ||
                (0 until device.interfaceCount).any {
                    device.getInterface(it).interfaceClass == UsbConstants.USB_CLASS_MASS_STORAGE
                }
        } != 1) return null
        val volume = context.getSystemService(StorageManager::class.java)?.storageVolumes
            ?.filter { it.isRemovable && it.state in listOf("mounted", "mounted_ro") }?.singleOrNull()
            ?: return null
        val root = volume.directory ?: return null
        accept {
            val proof = File(root, "fluxo-cert.sig")
            require(proof.canonicalFile == proof.absoluteFile && proof.isFile && proof.length() == 64L)
            val signature = ByteArray(64)
            java.io.DataInputStream(proof.inputStream()).use {
                it.readFully(signature)
                require(it.read() == -1)
            }
            val key = java.security.KeyFactory.getInstance("Ed25519").generatePublic(
                java.security.spec.X509EncodedKeySpec(Base64.getDecoder().decode(
                    "MCowBQYDK2VwAyEAt21+vyEBo6y31rsP9++nuDHUYPxxXKpCoYE3lw4jMt4=")))
            val verifier = java.security.Signature.getInstance("Ed25519")
            verifier.initVerify(key)
            verifier.update("fluxo-cert-v1 ${profile.siteName} ${profile.caHash}".toByteArray(Charsets.US_ASCII))
            require(verifier.verify(signature))
            val file = File(root, filename)
            require(file.canonicalFile == file.absoluteFile && file.isFile && file.length() in 1..4096)
            file.inputStream().use { input ->
                val bytes = ByteArray(4097)
                var n = 0
                while (n < bytes.size) {
                    val count = input.read(bytes, n, bytes.size - n)
                    if (count < 0) break
                    n += count
                }
                bytes.copyOf(n)
            }
        }
        return result
    }
}
