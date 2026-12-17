package systems.fluxo.player

import android.content.Context
import android.net.Uri
import android.util.Base64
import java.net.URI
import java.security.MessageDigest
import java.security.SecureRandom
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.PBEKeySpec

@ConsistentCopyVisibility
internal data class StartAddress private constructor(
    val url: String,
    private val host: String,
    private val port: Int,
) {
    fun allows(url: String): Boolean {
        val candidate = parse(url) ?: return false
        return host.equals(candidate.host, ignoreCase = true) && port == candidate.port
    }

    fun originUrl(): String = URI(url).resolve("/").toASCIIString()

    fun cmsPlayerKey(): String? = Uri.parse(url)
        .takeIf { it.path == "/player/" || it.path == "/player" }
        ?.getQueryParameter("key")?.takeIf(cmsKeyPattern::matches)

    fun cmsPlayerAddress(input: String): StartAddress? = input.trim().takeIf(cmsKeyPattern::matches)?.let { key ->
        parse(URI(url).resolve("/player/?key=$key").toASCIIString())
    }

    fun startRedirect(url: String): StartAddress? {
        val candidate = parse(url) ?: return null
        if (candidate.port != port) return null

        // Google Search has moved its country domains to google.com.
        if (port == 443 && (host.equals("google.de", true) || host.equals("www.google.de", true)) &&
            candidate.host.equals("www.google.com", true)) return candidate

        return candidate.takeIf {
            host.contains('.') && !host.startsWith("www.", ignoreCase = true) &&
                it.host.equals("www.$host", ignoreCase = true)
        }
    }

    companion object {
        private val explicitScheme = Regex("^[a-z][a-z0-9+.-]*://", RegexOption.IGNORE_CASE)
        private val cmsKeyPattern = Regex("[A-Za-z0-9_-]{4,64}")

        fun fromInput(input: String): StartAddress? {
            val address = input.trim()
            return parse(if (explicitScheme.containsMatchIn(address)) address else "https://$address")
        }

        fun parse(input: String): StartAddress? {
            val uri = runCatching { URI(input.trim()) }.getOrNull() ?: return null
            val host = uri.host ?: return null
            if (!"https".equals(uri.scheme, ignoreCase = true) || uri.rawUserInfo != null) return null
            if (uri.port != -1 && uri.port !in 1..65535) return null
            return StartAddress(uri.toASCIIString(), host, if (uri.port == -1) 443 else uri.port)
        }
    }
}

internal class PlayerSettings(context: Context) {
    private val preferences = context.getSharedPreferences("player", Context.MODE_PRIVATE)

    init {
        if (preferences.contains("service_pin_hash")) {
            preferences.edit().remove("service_pin_hash").remove("service_pin_salt").apply()
        }
    }

    val deviceId: String? get() = preferences.getString("device_id", null)
    val pinRevision: String? get() = preferences.getString("pin_hash", null)
    var preferredDisplayMode: String?
        get() = preferences.getString("preferred_display_mode", null)
        set(value) { preferences.edit().putString("preferred_display_mode", value).apply() }
    var pageScrolling: Boolean
        get() = preferences.getBoolean("page_scrolling", true)
        set(value) { preferences.edit().putBoolean("page_scrolling", value).apply() }
    val label: String get() = preferences.getString("label", "").orEmpty()
    val startAddress: StartAddress?
        get() = preferences.getString("start_url", null)?.let(StartAddress::parse)

    @Synchronized
    fun consumeSiteOrder(id: String, expires: Long): Boolean {
        if (!id.matches(Regex("[0-9a-f]{32}"))) return false
        val now = System.currentTimeMillis() / 1000
        val old = preferences.getStringSet("site_orders", emptySet()).orEmpty()
        val active = old.filter { (it.substringAfterLast(':').toLongOrNull() ?: 0) > now }.toMutableSet()
        if (active.size >= 32 || active.any { it.substringBefore(':') == id }) return false
        active.add("$id:$expires")
        return preferences.edit().putStringSet("site_orders", active).commit()
    }

    @Synchronized
    fun managedPlaybackKey(): String {
        preferences.getString("managed_playback_key", null)?.let { return it }
        val bytes = ByteArray(14).also(SecureRandom()::nextBytes)
        val key = "fx-" + bytes.joinToString("") { "%02x".format(it.toInt() and 0xff) }
        preferences.edit().putString("managed_playback_key", key).apply()
        return key
    }

    @Synchronized
    fun completeSetup(deviceId: String, label: String, address: StartAddress?, credential: PinCredential, admin: PinCredential?) {
        require(admin != null || preferences.contains("admin_hash"))
        editConfiguration(deviceId, label, address)
            .apply {
                if (admin != null) {
                    putString("admin_hash", admin.hash)
                    putString("admin_salt", admin.salt)
                }
            }
            .putString("pin_salt", credential.salt)
            .putString("pin_hash", credential.hash)
            .remove("pin_failures")
            .remove("pin_blocked_until")
            .apply()
    }

    @Synchronized
    fun provisionAdmin(credential: PinCredential): Boolean {
        if (deviceId == null || pinRevision == null || preferences.contains("admin_hash")) return false
        return preferences.edit().putString("admin_hash", credential.hash)
            .putString("admin_salt", credential.salt).commit()
    }

    fun setConfiguration(deviceId: String, label: String, address: StartAddress?) {
        editConfiguration(deviceId, label, address).apply()
    }

    private fun editConfiguration(deviceId: String, label: String, address: StartAddress?) = preferences.edit()
        .putString("device_id", deviceId)
        .putString("label", label.trim())
        .putString("start_url", address?.url)

    fun setLabel(label: String) {
        preferences.edit().putString("label", label.trim()).apply()
    }

    fun setStartAddress(address: StartAddress) {
        preferences.edit().putString("start_url", address.url).apply()
    }


    @Synchronized
    fun setPin(credential: PinCredential) {
        preferences.edit()
            .putString("pin_salt", credential.salt)
            .putString("pin_hash", credential.hash)
            .remove("pin_failures")
            .remove("pin_blocked_until")
            .apply()
    }

    @Synchronized
    fun checkAdmin(password: String): PinCheck {
        val now = System.currentTimeMillis()
        if (preferences.getLong("admin_retry", 0) > now) return PinCheck(waitSeconds = 3)
        val hash = preferences.getString("admin_hash", null)
        val salt = preferences.getString("admin_salt", null)
        if (hash != null && salt != null && PinCredential.adminValid(password) &&
            PinCredential(salt, hash).matches(password)) return PinCheck(accepted = true)
        preferences.edit().putLong("admin_retry", now + 3000).apply()
        return PinCheck()
    }

    @Synchronized
    fun checkPin(pin: String, password: String = ""): PinCheck {
        val now = System.currentTimeMillis()
        val blockedUntil = preferences.getLong("pin_blocked_until", 0)
        if (blockedUntil > now) return PinCheck(waitSeconds = (blockedUntil - now + 999) / 1000)

        val salt = preferences.getString("pin_salt", null)
        val hash = preferences.getString("pin_hash", null)
        if (password.isNotEmpty() && preferences.getLong("admin_retry", 0) > now) return PinCheck(waitSeconds = 3)
        val adminHash = preferences.getString("admin_hash", null)
        val adminSalt = preferences.getString("admin_salt", null)
        val verified = password.isEmpty() || (PinCredential.adminValid(password) && adminHash != null &&
            adminSalt != null && PinCredential(adminSalt, adminHash).matches(password))
        if (verified && PinCredential.accepts(pin) && salt != null && hash != null && PinCredential(salt, hash).matches(pin)) {
            preferences.edit().remove("pin_failures").remove("pin_blocked_until").apply()
            return PinCheck(accepted = true)
        }

        if (password.isNotEmpty()) preferences.edit().putLong("admin_retry", now + 3000).apply()
        val failures = preferences.getInt("pin_failures", 0) + 1
        if (failures < 5) {
            preferences.edit().putInt("pin_failures", failures).apply()
            return PinCheck()
        }
        preferences.edit().remove("pin_failures").putLong("pin_blocked_until", now + 30_000).apply()
        return PinCheck(waitSeconds = 30)
    }

}


internal data class PinCheck(val accepted: Boolean = false, val waitSeconds: Long = 0)

internal data class PinCredential(val salt: String, val hash: String) {
    fun matches(pin: String): Boolean {
        val expected = Base64.decode(hash, Base64.NO_WRAP)
        val actual = derive(pin, Base64.decode(salt, Base64.NO_WRAP))
        return MessageDigest.isEqual(expected, actual)
    }

    companion object {
        fun adminValid(value: String) = value.length in 16..96 && value.all { it in '!'..'~' }
        fun accepts(pin: String): Boolean = pin.length in 6..10 && pin.all { it in '0'..'9' }

        fun canSet(pin: String): Boolean {
            if (!accepts(pin)) return false
            val repeated = (1..3).any { period -> pin.indices.all { pin[it] == pin[it % period] } }
            val steps = pin.zipWithNext { a, b -> (b - a + 10) % 10 }
            return !repeated && !steps.all { it == 1 } && !steps.all { it == 9 }
        }

        fun create(pin: String): PinCredential {
            val salt = ByteArray(16).also(SecureRandom()::nextBytes)
            return PinCredential(
                Base64.encodeToString(salt, Base64.NO_WRAP),
                Base64.encodeToString(derive(pin, salt), Base64.NO_WRAP),
            )
        }

        private fun derive(pin: String, salt: ByteArray): ByteArray {
            val spec = PBEKeySpec(pin.toCharArray(), salt, 210_000, 256)
            return try {
                SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).encoded
            } finally {
                spec.clearPassword()
            }
        }
    }
}
