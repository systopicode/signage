package systems.fluxo.player

import kotlin.math.roundToInt
import android.os.SystemClock
import android.text.TextUtils
import fi.iki.elonen.NanoHTTPD
import java.io.IOException
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.NetworkInterface
import java.net.Socket
import java.net.URLDecoder
import java.security.MessageDigest
import java.security.SecureRandom
import java.util.concurrent.CompletableFuture
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.SynchronousQueue
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit
import java.util.concurrent.TimeoutException
import org.json.JSONObject

internal data class CmsPlaybackReport(val page: String, val version: Int?)

internal class PlayerWeb(
    private val profile: PlayerOfficeProfile,
    private val settings: PlayerSettings,
    private val display: () -> OfficeDisplayState,
    private val version: String,
    private val logoSvg: String,
    private val assets: Map<String, ByteArray>,
    private val metrics: DeviceMetrics,
    private val certificate: SiteCertificate,
    private val status: () -> Pair<String, String>,
    private val viewport: () -> Pair<Int, Int>?,
    maintenanceServer: StartAddress?,
    private val cmsPlayback: () -> CmsPlaybackReport? = { null },
    private val pairing: () -> Boolean,
    private val showCode: (String, String) -> Unit,
    private val capture: ((PlayerCommandResult) -> Unit) -> Unit,
    private val action: (String, Map<String, String>, (String?) -> Unit) -> Unit,
) : NanoHTTPD(profile.address, PlayerOfficeProfile.PORT) {
    private val authority = "${profile.address}:${PlayerOfficeProfile.PORT}"
    private val origin = "https://$authority"
    private val random = SecureRandom()
    private val workers = ThreadPoolExecutor(0, 6, 20, TimeUnit.SECONDS, SynchronousQueue())
    private var adminSession = false
    private var session = ""
    private var sessionPinRevision: String? = null
    private var expiresAt = 0L
    private var nextLoginAt = 0L
    private val loginTokens = linkedSetOf<String>()
    private val formTokens = linkedSetOf<String>()
    private val siteMaintenance = SiteMaintenance(maintenanceServer, settings, profile)
    private var siteRequestInProgress = false
    private data class Notice(val message: String, val style: String, val session: String?, val expiresAt: Long)
    private val notices = linkedMapOf<String, Notice>()
    private var actionInProgress = false

    init {
        makeSecure(profile.tls.serverSocketFactory, arrayOf("TLSv1.2", "TLSv1.3"))
        setTempFileManagerFactory {
            object : TempFileManager {
                override fun clear() = Unit
                override fun createTempFile(filenameHint: String?): TempFile =
                    throw IOException("The PLAYER Config accepts forms in memory only.")
            }
        }
        setAsyncRunner(object : AsyncRunner {
            private val active = CopyOnWriteArrayList<ClientHandler>()

            override fun exec(handler: ClientHandler) {
                active.add(handler)
                try {
                    workers.execute(handler)
                } catch (_: java.util.concurrent.RejectedExecutionException) {
                    active.remove(handler)
                    handler.close()
                }
            }

            override fun closed(handler: ClientHandler) {
                active.remove(handler)
            }

            override fun closeAll() {
                active.forEach(ClientHandler::close)
            }
        })
    }

    override fun stop() {
        super.stop()
        workers.shutdownNow()
    }

    fun acceptsLocalConnections(): Boolean = try {
        val address = InetAddress.getByName(profile.address)
        if (NetworkInterface.getByInetAddress(address) == null) false else {
            Socket().use { it.connect(InetSocketAddress(address, PlayerOfficeProfile.PORT), 1_000) }
            true
        }
    } catch (_: IOException) {
        false
    }

    override fun useGzipWhenAccepted(response: Response) = false

    override fun serve(request: IHTTPSession): Response {
        val query = request.queryParameterString.orEmpty()
        val isHome = request.method == Method.GET && request.uri == "/config/"
        val noticeToken = if (isHome) NOTICE_QUERY.matchEntire(query)?.groupValues?.get(1) else null
        if (request.headers["host"] != authority || (query.isNotEmpty() && noticeToken == null)) {
            return reply(Response.Status.BAD_REQUEST, "Invalid address.")
        }
        if (request.method == Method.GET && request.uri == "/favicon.ico") return reply(Response.Status.NO_CONTENT, "")
        if (request.method == Method.GET && request.uri == "/health") {
            val state = JSONObject().put("service", "fluxo-player")
                .put("id", settings.deviceId ?: JSONObject.NULL).put("label", settings.label)
                .put("config", "/config/").put("screenshot", !pairing()).put("siteMaintenance", siteMaintenance.available)
                .put("projectFingerprint", siteMaintenance.projectFingerprint)
            metrics.read().reportTo(state)
            state.put("softwareVersion", version).put("softwarePackage", "APK")
            state.put("integrity", Integrity.state)
            val output = display()
            state.put("display", output.activeMode?.officeLabel() ?: "No active display")
            state.put("rotation", output.rotation?.label(output.activeMode))
            state.put("pageScrolling", settings.pageScrolling)
            state.put("playbackControls", siteMaintenance.available)
            viewport()?.let { (width, height) ->
                if (width > 0 && height > 0) {
                    state.put("playbackArea", JSONObject().put("width", width).put("height", height))
                }
            }
            val modes = output.modes.take(64).map {
                JSONObject().put("key", it.officeKey()).put("width", it.physicalWidth)
                    .put("height", it.physicalHeight).put("millihertz", (it.refreshRate * 1000).roundToInt())
            }
            if (modes.isNotEmpty()) state.put("displayModes", org.json.JSONArray(modes))
            output.selectedMode?.let { state.put("preferredDisplayMode", it) }
            output.rotation?.let { state.put("displayRotation", it.rotation) }
            val saved = settings.startAddress
            val automatic = if (saved == null) profile.playbackAddress(settings) else null
            automatic?.cmsPlayerKey()?.let { key ->
                state.put("managedPlayer", key)
            }
            (saved ?: automatic)?.cmsPlayerKey()?.let { key ->
                val digest = MessageDigest.getInstance("SHA-256").digest(key.encodeToByteArray())
                state.put("cmsKeyHash", digest.joinToString("") { "%02x".format(it.toInt() and 0xff) })
                cmsPlayback()?.let { playback ->
                    state.put("cmsPage", playback.page)
                    playback.version?.let { state.put("cmsVersion", it) }
                }
            }
            return response(Response.Status.OK, "application/json", state.toString())
        }
        if (!request.uri.startsWith("/config/")) return reply(Response.Status.NOT_FOUND, "Page not found.")
        val path = request.uri.removePrefix("/config")
        val cookies = request.headers["cookie"].orEmpty()
        if (request.method == Method.GET) {
            if (path == "/playback-status") {
                if (!authenticated(cookies)) return reply(Response.Status.UNAUTHORIZED, "Sign in again.")
                val (label, style) = status()
                return response(Response.Status.OK, "application/json",
                    with(metrics.read()) {
                        JSONObject().put("label", label).put("style", style)
                            .put("uptime", uptime).put("memory", memory).put("usb", usb)
                            .put("integrity", Integrity.label).put("temperature", temperatureText).put("storage", storageText).toString()
                    })
            }
            if (isHome) {
                val (signedIn, message) = synchronized(this) {
                    val signedIn = authenticated(cookies)
                    val notice = notices[noticeToken]
                    val message = if (notice != null && notice.session == session.takeIf { signedIn }) {
                        notices.remove(noticeToken)
                        notice.takeIf { SystemClock.elapsedRealtime() < notice.expiresAt }
                    } else null
                    signedIn to message
                }
                return synchronized(this) { page(signedIn && authenticated(cookies), message) }
            }
            val type = ASSET_TYPES[path]
            val asset = assets[path]
            if (type != null && asset != null) {
                return newFixedLengthResponse(Response.Status.OK, type, asset.inputStream(), asset.size.toLong())
                    .withSecurityHeaders()
            }
        }
        if (request.method != Method.POST) return reply(Response.Status.NOT_FOUND, "Page not found.")
        if (path == "/site-maintenance") {
            if (request.headers["origin"] != null || request.headers["x-fluxo-maintenance"] != "1") {
                return reply(Response.Status.FORBIDDEN, "Invalid maintenance request.")
            }
            return siteAction(form(request)?.get("ticket").orEmpty())
        }
        if (request.headers["origin"] != origin) return reply(Response.Status.FORBIDDEN, "Invalid request origin.")
        val fields = form(request) ?: return reply(Response.Status.BAD_REQUEST, "Invalid form data.")
        if (path == "/login") return login(fields["code"].orEmpty(), fields["admin"].orEmpty(), fields["_submission"], cookies)
        if (path == "/screenshot") return screenshot(fields["_submission"], cookies)
        if (path !in ACTIONS && path !in setOf("/logout", "/lock", "/unlock")) {
            return reply(Response.Status.NOT_FOUND, "Action not found.")
        }
        val rejection = synchronized(this) {
            if (!authenticated(cookies)) return redirect("Sign in again.")
            if (path == "/unlock" || path == "/lock") {
                if (actionInProgress || !formTokens.remove(fields["_submission"]) || settings.deviceId == null)
                    return redirect("This form expired.", cookies)
                if (path == "/unlock" && !settings.checkAdmin(fields["admin"].orEmpty()).accepted)
                    return redirect("Check the admin password and try again.", cookies)
                return beginSession(path == "/unlock", SystemClock.elapsedRealtime())
            }
            if (path == "/logout") {
                if (!formTokens.remove(fields["_submission"])) return redirect("This form expired.", cookies)
                adminSession = false
                expiresAt = 0
                formTokens.clear()
                return redirect().apply {
                    addHeader("Set-Cookie", "__Host-fluxo=; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=0")
                }
            }
            when {
                !adminSession && path !in setOf("/play", "/reload", "/demo", "/certificate", "/playback-scroll", "/display-rotation", "/display-output") -> "Sign in with the admin password."
                fields["_submission"] !in formTokens -> "This form was already submitted or has expired."
                actionInProgress -> "The PLAYER is applying another change. Try again."
                else -> {
                    formTokens.remove(fields["_submission"])
                    actionInProgress = true
                    null
                }
            }
        }
        if (rejection != null) return redirect(rejection, cookies)
        if (path == "/enroll") {
            val device = settings.deviceId
            val code = try {
                device?.takeIf { !pairing() && settings.startAddress == null }?.let { profile.connectionCode(it) }
            } finally {
                synchronized(this) { actionInProgress = false }
            }
            return synchronized(this) {
                if (!authenticated(cookies)) redirect("Sign in again.")
                else if (code == null) redirect("Check the SERVER certificate, connection and registration.", cookies)
                else {
                    showCode(requireNotNull(device), code)
                    redirect("Read the code on the PLAYER display.", cookies, "good")
                }
            }
        }
        val result = CompletableFuture<String?>()
        return try {
            try {
                action(path, fields - "_submission") { error ->
                    synchronized(this) {
                        if (result.complete(error)) actionInProgress = false
                    }
                }
            } catch (error: RuntimeException) {
                synchronized(this) {
                    if (result.completeExceptionally(error)) actionInProgress = false
                }
            }
            val error = result.get(28, TimeUnit.SECONDS)
            val message = when {
                authenticated(cookies) -> "Applied."
                settings.startAddress == null && profile.server != null -> "PLAYER saved. Add it and choose a page in the CMS. Use the device PIN to open Config again."
                else -> "Saved. Sign in with the device PIN."
            }
            redirect(error ?: message, cookies, style = if (error == null) "good" else "error")
        } catch (_: java.util.concurrent.ExecutionException) {
            redirect("Could not finish the action.", cookies)
        } catch (_: TimeoutException) {
            redirect("The PLAYER did not respond. Check its status.", cookies)
        } catch (_: InterruptedException) {
            Thread.currentThread().interrupt()
            reply(Response.Status.SERVICE_UNAVAILABLE, "PLAYER unreachable.")
        }
    }

    private fun screenshot(token: String?, cookies: String): Response {
        val result = CompletableFuture<PlayerCommandResult>()
        synchronized(this) {
            if (!authenticated(cookies)) return reply(Response.Status.UNAUTHORIZED, "Sign in again.")

            if (token !in formTokens) return reply(Response.Status.FORBIDDEN, "Reload Config and try again.")
            if (actionInProgress) return reply(Response.Status.CONFLICT, "The PLAYER is busy. Try again.")
            actionInProgress = true
        }
        val frame = try {
            capture { captured ->
                synchronized(this) {
                    if (result.complete(captured)) actionInProgress = false
                }
            }
            result.get(8, TimeUnit.SECONDS) as? PlayerCommandResult.Captured
        } catch (error: RuntimeException) {
            synchronized(this) {
                if (result.completeExceptionally(error)) actionInProgress = false
            }
            null
        } catch (_: TimeoutException) {
            null
        } catch (_: InterruptedException) {
            Thread.currentThread().interrupt()
            null
        }
        synchronized(this) {
            if (!authenticated(cookies)) return reply(Response.Status.UNAUTHORIZED, "Sign in again.")
        }
        if (frame == null) return reply(Response.Status.SERVICE_UNAVAILABLE, "No playback image is available. Try again.")
        return newFixedLengthResponse(Response.Status.OK, "image/jpeg", frame.jpeg.inputStream(),
            frame.jpeg.size.toLong()).withSecurityHeaders()
    }

    private fun siteAction(ticket: String): Response {
        synchronized(this) {
            if (siteRequestInProgress || actionInProgress) return reply(Response.Status.CONFLICT, "The PLAYER is busy.")
            siteRequestInProgress = true
        }
        return try {
            val order = siteMaintenance.claim(ticket) ?: return reply(Response.Status.FORBIDDEN, "No matching site order.")
            val name = order.getString("action")
            if (name == "screenshot") {
                val result = CompletableFuture<PlayerCommandResult>()
                capture(result::complete)
                val image = result.get(8, TimeUnit.SECONDS) as? PlayerCommandResult.Captured
                    ?: return reply(Response.Status.SERVICE_UNAVAILABLE, "No playback image is available.")
                return newFixedLengthResponse(Response.Status.OK, "image/jpeg", image.jpeg.inputStream(),
                    image.jpeg.size.toLong()).withSecurityHeaders()
            }
            val parameters = order.getJSONObject("parameters")
            val arguments = if (name == "display") {
                mapOf("mode" to parameters.getString("mode")).let { mode ->
                    if (parameters.has("rotation")) mode + ("rotation" to parameters.getString("rotation")) else mode
                }
            } else if (name == "label") {
                mapOf("label" to parameters.getString("name"))
            } else if (name == "scrollOn" || name == "scrollOff") {
                mapOf("scroll" to if (name == "scrollOn") "1" else "0")
            } else emptyMap()
            val path = when (name) {
                "label" -> "/site-label"
                "scrollOn", "scrollOff" -> "/playback-scroll"
                "reload" -> "/reload"
                "play" -> "/play"
                "startDemo" -> "/site-demo-start"
                "endDemo" -> "/site-demo-end"
                "display" -> "/display-output"
                else -> return reply(Response.Status.FORBIDDEN, "Unsupported maintenance action.")
            }
            val result = CompletableFuture<String?>()
            action(path, arguments, result::complete)
            val error = result.get(12, TimeUnit.SECONDS)
            if (error == null) reply(Response.Status.NO_CONTENT, "") else reply(Response.Status.CONFLICT, error)
        } catch (_: Exception) {
            reply(Response.Status.SERVICE_UNAVAILABLE, "The maintenance request did not complete.")
        } finally {
            synchronized(this) { siteRequestInProgress = false }
        }
    }

    private fun form(request: IHTTPSession): Map<String, String>? {
        if (request.headers["transfer-encoding"] != null ||
            request.headers["content-type"]?.substringBefore(';') != "application/x-www-form-urlencoded") return null
        val maximum = if (request.uri == "/config/certificate") 8192 else 4096
        val count = request.headers["content-length"]?.toIntOrNull()?.takeIf { it in 1..maximum } ?: return null
        return runCatching {
            val bytes = ByteArray(count)
            var remaining = count
            while (remaining > 0) {
                val read = request.inputStream.read(bytes, count - remaining, remaining)
                if (read <= 0) return null
                remaining -= read
            }
            bytes.toString(Charsets.UTF_8).split('&').associate { entry ->
                val key = URLDecoder.decode(entry.substringBefore('='), "UTF-8")
                key to URLDecoder.decode(entry.substringAfter('=', ""), "UTF-8")
            }
        }.getOrNull()
    }

    @Synchronized
    private fun login(code: String, password: String, token: String?, cookies: String): Response {
        val now = SystemClock.elapsedRealtime()
        if (!loginTokens.remove(token)) return redirect("Sign in again.", cookies)
        if (now < nextLoginAt) return redirect("Wait a moment and sign in again.", cookies)
        nextLoginAt = now + 800
        val revision = settings.pinRevision
        if (revision != null) {
            val check = settings.checkPin(code, password)
            if (check.waitSeconds > 0) return redirect("Try again in ${check.waitSeconds} seconds.", cookies)
            if (!check.accepted || revision != settings.pinRevision) return redirect("Check the device PIN and admin password.", cookies)
        } else if (settings.deviceId != null || !MessageDigest.isEqual(profile.accessCode.toByteArray(), code.toByteArray())) {
            return redirect("Incorrect setup code.", cookies)
        }
        return beginSession(revision == null || password.isNotEmpty(), now)
    }

    private fun beginSession(elevated: Boolean, now: Long): Response {
        val revision = settings.pinRevision
        adminSession = elevated
        session = randomToken(32)
        formTokens.clear()
        loginTokens.clear()
        sessionPinRevision = revision
        expiresAt = now + 10 * 60 * 1000
        return redirect().apply {
            addHeader("Set-Cookie", "__Host-fluxo=$session; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=600")
        }
    }

    @Synchronized
    private fun redirect(message: String? = null, cookies: String = "", style: String = "error"): Response {
        val target = if (message == null) "/config/" else {
            val now = SystemClock.elapsedRealtime()
            notices.entries.removeAll { it.value.expiresAt <= now }
            if (notices.size >= 24) notices.remove(notices.keys.first())
            val token = randomToken(16)
            notices[token] = Notice(message, style, session.takeIf { authenticated(cookies) }, now + 60_000)
            "/config/?notice=$token"
        }
        return reply(Response.Status.REDIRECT_SEE_OTHER, "").apply { addHeader("Location", target) }
    }

    @Synchronized
    private fun authenticated(cookies: String): Boolean {
        if (SystemClock.elapsedRealtime() >= expiresAt || sessionPinRevision != settings.pinRevision) return false
        if (sessionPinRevision == null && settings.deviceId != null) return false
        val token = cookies.split(';').map(String::trim).firstOrNull { it.startsWith("__Host-fluxo=") }
        return token != null && MessageDigest.isEqual(token.substringAfter('=').toByteArray(), session.toByteArray())
    }

    @Synchronized
    private fun page(authenticated: Boolean, notice: Notice? = null): Response {
        val admin = authenticated && adminSession && SystemClock.elapsedRealtime() < expiresAt
        val token = submissionField(authenticated)
        val current = settings.deviceId
        val prefix = PlayerBranding.DEVICE_PREFIX
        val (playbackLabel, playbackStyle) = status()
        val loginInput = if (current == null) "maxlength=\"64\"" else "inputmode=\"numeric\" maxlength=\"10\""
        val feedback = notice?.let { "<p class=\"status-${it.style}\" role=\"status\">${escape(it.message)}</p>" }.orEmpty()
        val managedAvailable = profile.server != null
        val managedSetup = current == null && managedAvailable
        val startUrl = """<label>Start URL<input name="url" maxlength="2048" value="${escape(settings.startAddress?.url.orEmpty())}"${if (managedAvailable) "" else " required"}></label>"""
        val startSetting = if (managedAvailable && (current == null || settings.startAddress == null)) """
            <details><summary>Use a custom start URL</summary><div class="detail-body">$startUrl</div></details>
        """ else startUrl
        val deviceForm = if (!admin) "" else """
            <form method="post" action="./save">
              $token
              <label>Device ID<span class="identity-input"><span>$prefix</span><input name="id"
                inputmode="numeric" pattern="[0-9]{4}" maxlength="4" placeholder="1002" value="${escape(current.orEmpty())}" ${if (current == null) "" else "readonly"} required></span></label>
              <label>Device name (optional)<input name="label" maxlength="80" value="${escape(settings.label)}"></label>
              ${if (managedSetup) "" else startSetting}
              ${if (current == null) "" else """
              <input type="hidden" name="web_page" value="1">
              <label class="check"><input name="scroll" type="checkbox" value="1"${if (settings.pageScrolling) " checked" else ""}>Allow page scrolling</label>"""}
              <label>${if (current == null) "Device PIN" else "New device PIN (optional)"}<input name="pin" type="password"
                inputmode="numeric" pattern="[0-9]{6,10}" maxlength="10" autocomplete="new-password" ${if (current == null) "required" else ""}></label>
              ${if (current == null) "<p>Use 6 to 10 digits for the device PIN.</p>" else ""}
              ${if (current == null) """
                <label>Web admin password<input name="admin" type="password" minlength="16" maxlength="96" required autocomplete="new-password"></label>
                <label>Confirm web admin password<input name="repeatAdmin" type="password" minlength="16" maxlength="96" required autocomplete="new-password"></label>
                <p>Save a unique password in Passbolt. Use 16 to 96 printable ASCII characters without spaces.</p>""" else ""}
              <button class="primary">${if (managedSetup) "Save PLAYER" else if (current == null) "Save and start" else "Save"}</button>
              ${if (managedSetup) "<p>Choose the page for this PLAYER in the CMS.</p>$startSetting" else ""}
            </form>
        """
        val content = if (!authenticated) """
            <div class="config-heading"><h1>PLAYER Config</h1></div><section><h2>Sign in</h2>
            $feedback
            <form method="post" action="./login">
              $token
              <label>${if (current == null) "Setup code" else "Device PIN"}<input name="code" type="password"
              $loginInput required autofocus></label>

              <button class="primary">Sign in</button>
            </form></section>
        """ else """
            <div class="config-heading">
              <div><h1>${if (current == null) "Set up PLAYER" else "PLAYER Config"}</h1>
              ${if (current == null) "" else """<p class="device-identity"><strong>${escape(settings.label)}</strong> <span>Device ID · $prefix${escape(current)}</span></p>"""}
              </div>
              <div class="session-actions">
              <form method="post" action="./logout">$token<button>Sign out</button></form>
              ${if (current == null) "" else if (admin) """<form method="post" action="./lock">$token<button>Lock admin settings</button></form>"""
              else """<button id="admin-toggle" type="button">Unlock admin settings</button><dialog id="admin-access" aria-labelledby="admin-title" aria-describedby="admin-note">
<form method="post" action="./unlock">$token<h2 id="admin-title">Unlock admin settings</h2>
<p class="note" id="admin-note">Admin access lasts up to 10 minutes.</p>
<label>Admin password<input name="admin" type="password" maxlength="96" required autocomplete="current-password"></label>
<div class="actions"><button type="button">Cancel</button><button type="submit" class="primary">Unlock</button></div>
</form></dialog>"""}
              </div>
            </div>
            $feedback
            ${if (current == null && admin) certificateForm(token) else ""}
            ${if (admin && current != null && managedAvailable && settings.startAddress == null) """
                <section><h2>Connect PLAYER</h2>
                <form method="post" action="./enroll">$token<button class="primary">Show code on PLAYER</button></form>
                </section>
            """ else ""}
            ${if (current == null) deviceForm else """
            <section><h2>Playback</h2>
            <p><span id="playback-state" class="status-badge status-$playbackStyle" role="status">${escape(playbackLabel)}</span></p>
            <dl class="device-metrics">
              <div><dt>Uptime</dt><dd id="uptime">${escape(metrics.read().uptime)}</dd></div>
<div><dt>RAM available / total</dt><dd id="memory">${escape(metrics.read().memory)}</dd></div>
<div><dt>USB devices</dt><dd id="usb">${escape(metrics.read().usb)}</dd></div>
<div><dt>CPU temperature</dt><dd id="temperature">${escape(metrics.read().temperatureText)}</dd></div>
              <div><dt>Software integrity</dt><dd id="integrity">${escape(Integrity.label)}</dd></div>
              <div><dt>Storage</dt><dd id="storage">${escape(metrics.read().storageText)}</dd></div>
            </dl>
            <form class="actions" method="post" action="./play">
              $token
              <button class="primary">Start playback</button>
              <button formaction="./reload">Reload page</button>
              <button formaction="./demo">Start demo</button>
            </form>
            ${if (admin) "" else """
            <form method="post" action="./playback-scroll">$token
              <input type="hidden" name="scroll" value="${if (settings.pageScrolling) "0" else "1"}">
              <button>${if (settings.pageScrolling) "Disable page scrolling" else "Allow page scrolling"}</button>
            </form>"""}
            </section>
            ${if (certificate.available) certificateForm(token) else ""}
            ${if (!admin) "" else """
            <details id="device-settings"><summary>Device settings</summary><div class="detail-body">$deviceForm</div></details>
            """}
            ${displaySettings(display(), token)}
            <section id="screenshot" aria-labelledby="screenshot-heading">
              <h2 id="screenshot-heading">Screenshot</h2>
              <form id="take-screenshot" method="post" action="./screenshot">
                $token
                <button class="primary">Take screenshot</button>
              </form>
              <p id="screenshot-status" role="status" hidden></p>
              <img id="screenshot-image" alt="Current PLAYER output" hidden>
            </section>
"""}
        """
        return response(Response.Status.OK, "text/html; charset=utf-8", """
            <!doctype html><html lang="en"><head><meta charset="utf-8">
            <meta name="viewport" content="width=device-width, initial-scale=1">
            <title>PLAYER · fluxo Config</title><link rel="icon" type="image/svg+xml" href="data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNTYgMjU2IiBmaWxsPSIjZmNiNjBjIj48cGF0aCBkPSJNMjA4LDQwSDQ4QTI0LDI0LDAsMCwwLDI0LDY0VjE3NmEyNCwyNCwwLDAsMCwyNCwyNEgyMDhhMjQsMjQsMCwwLDAsMjQtMjRWNjRBMjQsMjQsMCwwLDAsMjA4LDQwWm04LDEzNmE4LDgsMCwwLDEtOCw4SDQ4YTgsOCwwLDAsMS04LThWNjRhOCw4LDAsMCwxLDgtOEgyMDhhOCw4LDAsMCwxLDgsOFptLTQ4LDQ4YTgsOCwwLDAsMS04LDhIOTZhOCw4LDAsMCwxLDAtMTZoNjRBOCw4LDAsMCwxLDE2OCwyMjRabS0zLjU2LTExMC42Ni00OC0zMkE4LDgsMCwwLDAsMTA0LDg4djY0YTgsOCwwLDAsMCwxMi40NCw2LjY2bDQ4LTMyYTgsOCwwLDAsMCwwLTEzLjMyWk0xMjAsMTM3LjA1VjEwM2wyNS41OCwxN1oiIC8+PC9zdmc+"><link rel="stylesheet" href="./player-ui.css">
            <script src="./player-ui.js" defer></script></head>
            <body><header aria-label="fluxo PLAYER">$logoSvg</header>
            <main>$content<p id="pending" class="status-warning" role="status" hidden>Applying changes …</p></main>
            <footer>© 2026 systopic GmbH · <a href="https://fluxo.systems/fluxo-signage/">fluxo.systems</a> · ${escape(version)}</footer>
            </body></html>
        """.trimIndent())
    }

    @Synchronized
    private fun submissionField(authenticated: Boolean): String {
        val tokens = if (authenticated) formTokens else loginTokens
        val token = randomToken(16)
        if (tokens.size >= 24) tokens.remove(tokens.first())
        tokens.add(token)
        return """<input type="hidden" name="_submission" value="$token">"""
    }

    private fun randomToken(size: Int): String =
        android.util.Base64.encodeToString(ByteArray(size).also(random::nextBytes),
            android.util.Base64.URL_SAFE or android.util.Base64.NO_WRAP or android.util.Base64.NO_PADDING)

    private fun certificateForm(token: String): String {
        if (!certificate.available) return "<p class='note'>SERVER certificate import requires the matching site import APK and office profile.</p>"
        val button = if (certificate.buttonReady) "Insert the exported USB drive and briefly press CERT (Recovery) while running. Or upload the certificate here."
            else "USB button unavailable. Upload the exported certificate here."
        return """
            <details id="certificate"><summary>SERVER certificate</summary><div class="detail-body">
              <p>$button</p>
              <p>Expected SHA-256</p><code class="certificate-hash">${profile.caHash}</code>
              <form id="certificate-upload" method="post" action="./certificate">
                $token<input type="hidden" name="certificate">
                <label>${certificate.filename}<input type="file" accept=".crt,.pem,.cer" required></label>
                <p role="status">${escape(certificate.result)}</p>
                <button class="primary">Verify and import</button>
              </form>
            </div></details>
        """
    }

    private fun displaySettings(state: OfficeDisplayState, token: String): String {
        val hdr = if (state.hdrSupported) " · HDR available" else ""
        val active = state.activeMode?.let { it.officeLabel() + hdr } ?: "No active display"
        val rotation = state.rotation?.let { current ->
            val options = OfficeRotation.entries.joinToString("") {
                "<option value=\"${it.rotation}\"${if (it == current) " selected" else ""}>${it.label(state.activeMode)}</option>"
            }
            """<label>System rotation<select name="rotation">$options</select></label>"""
        }.orEmpty()
        val options = state.modes.groupBy { it.officeResolution() }.entries.joinToString("") { (resolution, modes) ->
            val rates = modes.joinToString("") {
                val key = it.officeKey()
                val selected = if (key == state.selectedMode) " selected" else ""
                "<option value=\"$key\"$selected data-mhz=\"${(it.refreshRate * 1000).roundToInt()}\" >${it.officeRate()}</option>"
            }
            "<optgroup label=\"$resolution\">$rates</optgroup>"
        }
        return """
            <details id="display"><summary>Display</summary><div class="detail-body">
            <p class="display-signal"><strong>Display signal</strong>
              <span class="status-badge status-${if (state.activeMode == null) "warning" else "good"}">$active</span>
            </p>
            <form method="post" action="./display-output">
              $token
              <label>Output mode<select id="display-mode" name="mode">
                <option value="auto">Automatic</option>$options
              </select></label>
              <div id="display-mode-fields" class="monitor-size" hidden>
                <label>Resolution<select id="display-resolution"></select></label>
                <label>Refresh rate<select id="display-rate"></select></label>
              </div>
              <fieldset hidden disabled id="manual-signal">
                <legend>Match an Android output mode</legend>
                <div class="monitor-size">
                  <label>Width (px)<input type="number" min="1" max="16384" required></label>
                  <label>Height (px)<input type="number" min="1" max="16384" required></label>
                  <label>Refresh rate (Hz)<input type="number" min="1" max="1000" step="0.001" required></label>
                </div>
                <p>Only signals reported by Android are available. For other formats configure the HDMI controller first.</p>
              </fieldset>
              $rotation
              <button class="primary">Apply</button>
            </form>
            </div></details>
        """
    }

    private fun escape(value: String) = TextUtils.htmlEncode(value)

    private fun reply(status: Response.Status, value: String) = response(status, "text/plain; charset=utf-8", value)

    private fun response(status: Response.Status, type: String, body: String): Response =
        newFixedLengthResponse(status, type, body).withSecurityHeaders()

    private fun Response.withSecurityHeaders(): Response = apply {
        closeConnection(true)
        addHeader("Cache-Control", "no-store")
        addHeader("X-Content-Type-Options", "nosniff")
        addHeader("Referrer-Policy", "same-origin")
        addHeader("Content-Security-Policy", "default-src 'none'; style-src 'self'; font-src 'self'; script-src 'self'; img-src 'self' blob: data:; connect-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'")
    }

    companion object {
        private val NOTICE_QUERY = Regex("notice=([a-zA-Z0-9_-]{22})")
        private val ASSET_TYPES = mapOf(
            "/inter.woff2" to "font/woff2",
            "/player-ui.css" to "text/css; charset=utf-8",
            "/player-ui.js" to "application/javascript; charset=utf-8",
        )
        private val ACTIONS = setOf("/enroll", "/certificate", "/save", "/demo", "/play", "/reload", "/display-rotation",
            "/display-output", "/playback-scroll")
    }
}
