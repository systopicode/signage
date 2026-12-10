package systems.fluxo.player

import android.os.SystemClock
import android.text.TextUtils
import fi.iki.elonen.NanoHTTPD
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

internal class PlayerWeb(
    private val profile: PlayerOfficeProfile,
    private val settings: PlayerSettings,
    private val display: () -> OfficeDisplayState,
    private val version: String,
    private val assets: Map<String, ByteArray>,
    private val action: (String, Map<String, String>, (String?) -> Unit) -> Unit,
) : NanoHTTPD(profile.address, PlayerOfficeProfile.PORT) {
    private val authority = "${profile.address}:${PlayerOfficeProfile.PORT}"
    private val origin = "https://$authority"
    private val random = SecureRandom()
    private val workers = ThreadPoolExecutor(0, 6, 20, TimeUnit.SECONDS, SynchronousQueue())
    private var session = ""
    private var sessionPinRevision: String? = null
    private var expiresAt = 0L
    private var nextLoginAt = 0L
    private val loginTokens = linkedSetOf<String>()
    private val formTokens = linkedSetOf<String>()
    private data class Notice(val message: String, val session: String?, val expiresAt: Long)
    private val notices = linkedMapOf<String, Notice>()
    private var actionInProgress = false

    init {
        makeSecure(profile.tls.serverSocketFactory, arrayOf("TLSv1.2", "TLSv1.3"))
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

    override fun useGzipWhenAccepted(response: Response) = false

    override fun serve(request: IHTTPSession): Response {
        val query = request.queryParameterString.orEmpty()
        val isHome = request.method == Method.GET && request.uri == "/"
        val noticeToken = if (isHome) NOTICE_QUERY.matchEntire(query)?.groupValues?.get(1) else null
        if (request.headers["host"] != authority || (query.isNotEmpty() && noticeToken == null)) {
            return reply(Response.Status.BAD_REQUEST, "Ungültige Adresse.")
        }
        if (request.method == Method.GET && request.uri == "/health") {
            val state = JSONObject().put("service", "fluxo-player")
                .put("id", settings.deviceId ?: JSONObject.NULL).put("label", settings.label)
            return response(Response.Status.OK, "application/json", state.toString())
        }
        val cookies = request.headers["cookie"].orEmpty()
        if (request.method == Method.GET) {
            if (isHome) {
                val (signedIn, message) = synchronized(this) {
                    val signedIn = authenticated(cookies)
                    val notice = notices[noticeToken]
                    val message = if (notice != null && notice.session == session.takeIf { signedIn }) {
                        notices.remove(noticeToken)
                        notice.message.takeIf { SystemClock.elapsedRealtime() < notice.expiresAt }
                    } else null
                    signedIn to message
                }
                return page(signedIn, message)
            }
            val type = ASSET_TYPES[request.uri]
            val asset = assets[request.uri]
            if (type != null && asset != null) {
                return newFixedLengthResponse(Response.Status.OK, type, asset.inputStream(), asset.size.toLong())
                    .withSecurityHeaders()
            }
        }
        if (request.method != Method.POST) return reply(Response.Status.NOT_FOUND, "Seite nicht gefunden.")
        if (request.headers["origin"] != origin) return reply(Response.Status.FORBIDDEN, "Ungültiger Ursprung.")
        val fields = form(request) ?: return reply(Response.Status.BAD_REQUEST, "Ungültige Formulardaten.")
        if (request.uri == "/login") return login(fields["code"].orEmpty(), fields["_submission"], cookies)
        if (request.uri !in ACTIONS && request.uri != "/logout") {
            return reply(Response.Status.NOT_FOUND, "Aktion nicht gefunden.")
        }
        val rejection = synchronized(this) {
            if (!authenticated(cookies)) return redirect("Bitte erneut anmelden.")
            if (request.uri == "/logout" && !actionInProgress && formTokens.remove(fields["_submission"])) {
                expiresAt = 0
                formTokens.clear()
                return redirect().apply {
                    addHeader("Set-Cookie", "__Host-fluxo=; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=0")
                }
            }
            when {
                fields["_submission"] !in formTokens -> "Dieses Formular wurde bereits abgeschickt oder ist abgelaufen."
                actionInProgress -> "Der Player verarbeitet noch eine Änderung. Bitte erneut versuchen."
                else -> {
                    formTokens.remove(fields["_submission"])
                    actionInProgress = true
                    null
                }
            }
        }
        if (rejection != null) return redirect(rejection, cookies)
        val result = CompletableFuture<String?>()
        return try {
            try {
                action(request.uri, fields - "_submission") { error ->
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
            val message = if (authenticated(cookies)) "Übernommen."
                else "Gespeichert. Bitte mit der Geräte-PIN anmelden."
            redirect(error ?: message, cookies)
        } catch (_: java.util.concurrent.ExecutionException) {
            redirect("Die Aktion konnte nicht abgeschlossen werden.", cookies)
        } catch (_: TimeoutException) {
            redirect("Keine Rückmeldung vom Player. Bitte den Zustand prüfen.", cookies)
        } catch (_: InterruptedException) {
            Thread.currentThread().interrupt()
            reply(Response.Status.SERVICE_UNAVAILABLE, "Player nicht erreichbar.")
        }
    }

    private fun form(request: IHTTPSession): Map<String, String>? {
        if (request.headers["transfer-encoding"] != null ||
            request.headers["content-type"]?.substringBefore(';') != "application/x-www-form-urlencoded") return null
        val count = request.headers["content-length"]?.toIntOrNull()?.takeIf { it in 1..4096 } ?: return null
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
    private fun login(code: String, token: String?, cookies: String): Response {
        val now = SystemClock.elapsedRealtime()
        if (!loginTokens.remove(token)) return redirect("Bitte erneut anmelden.", cookies)
        if (now < nextLoginAt) return redirect("Bitte kurz warten und erneut anmelden.", cookies)
        nextLoginAt = now + 800
        val revision = settings.pinRevision
        if (revision != null) {
            val check = settings.checkPin(code)
            if (check.waitSeconds > 0) return redirect("Bitte in ${check.waitSeconds} Sekunden erneut versuchen.", cookies)
            if (!check.accepted || revision != settings.pinRevision) return redirect("Geräte-PIN ungültig.", cookies)
        } else if (settings.deviceId != null || !MessageDigest.isEqual(profile.accessCode.toByteArray(), code.toByteArray())) {
            return redirect("Zugangscode ungültig.", cookies)
        }
        session = randomToken(32)
        formTokens.clear()
        loginTokens.clear()
        sessionPinRevision = revision
        expiresAt = now + 15 * 60 * 1000
        return redirect().apply {
            addHeader("Set-Cookie", "__Host-fluxo=$session; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=900")
        }
    }

    @Synchronized
    private fun redirect(message: String? = null, cookies: String = ""): Response {
        val target = if (message == null) "/" else {
            val now = SystemClock.elapsedRealtime()
            notices.entries.removeAll { it.value.expiresAt <= now }
            if (notices.size >= 24) notices.remove(notices.keys.first())
            val token = randomToken(16)
            notices[token] = Notice(message, session.takeIf { authenticated(cookies) }, now + 60_000)
            "/?notice=$token"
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

    private fun page(authenticated: Boolean, message: String? = null): Response {
        val token = submissionField(authenticated)
        val current = settings.deviceId
        val loginInput = if (current == null) "maxlength=\"64\"" else "inputmode=\"numeric\" maxlength=\"10\""
        val feedback = message?.let { "<p role=\"status\">${escape(it)}</p>" }.orEmpty()
        val content = if (!authenticated) """
            <h1>Player anmelden</h1>
            $feedback
            <form method="post" action="/login">
              $token
              <label>${if (current == null) "Zugangscode" else "Geräte-PIN"}<input name="code" type="password"
              $loginInput required autofocus></label>
              <button class="primary">Anmelden</button>
            </form>
        """ else """
            <h1>${if (current == null) "Player einrichten" else "Player-Einstellungen"}</h1>
            $feedback
            <form method="post" action="/save">
              $token
              <label>Geräte-ID<input name="id" inputmode="numeric" pattern="[0-9]{4}" maxlength="4"
                value="${escape(current.orEmpty())}" required></label>
              <label>Label<input name="label" maxlength="80" value="${escape(settings.label)}"></label>
              <label>Start-URL<input name="url" maxlength="2048" value="${escape(settings.startAddress?.url.orEmpty())}" required></label>
              <label>${if (current == null) "Geräte-PIN" else "Neue Geräte-PIN (optional)"}<input name="pin" type="password"
                inputmode="numeric" pattern="[0-9]{6,10}" maxlength="10" autocomplete="new-password" ${if (current == null) "required" else ""}></label>
              <button class="primary">Speichern und starten</button>
            </form>
            <section><h2>Ausspielung</h2>
            <form class="actions" method="post" action="/demo">
              $token
              <button>Testbild anzeigen</button>
              ${if (current == null) "" else """<button formaction="/play">Ausspielung starten</button><button formaction="/reload">Seite neu laden</button>"""}
              <button formaction="/logout">Abmelden</button>
            </form>
            </section>
            ${displaySettings(display(), token)}
        """
        return response(Response.Status.OK, "text/html; charset=utf-8", """
            <!doctype html><html lang="de"><head><meta charset="utf-8">
            <meta name="viewport" content="width=device-width, initial-scale=1">
            <title>fluxo PLAYER</title><link rel="stylesheet" href="/player-ui.css">
            <script src="/player-ui.js" defer></script></head>
            <body><header><img src="/fluxo-logo.png" alt="fluxo PLAYER" width="192" height="66"></header>
            <main>$content<p id="pending" role="status" hidden>Wird verarbeitet …</p></main>
            <footer>© 2026 systopic GmbH · <a href="https://fluxo.systems/player-app">fluxo.systems</a> · ${escape(version)}</footer>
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

    private fun displaySettings(state: OfficeDisplayState, token: String): String {
        val hdr = if (state.hdrSupported) " · HDR verfügbar" else ""
        val active = state.activeMode?.let { it.officeLabel() + hdr } ?: "Keine aktive Anzeige"
        val rotation = state.rotation?.let { current ->
            val options = OfficeRotation.entries.joinToString("") {
                "<option value=\"${it.rotation}\"${if (it == current) " selected" else ""}>${it.label(state.activeMode)}</option>"
            }
            """<form method="post" action="/display-rotation">
              $token
              <label>Systemrotation<select name="rotation">$options</select></label>
              <button>Rotation anwenden</button>
            </form>"""
        }.orEmpty()
        val options = state.modes.groupBy { it.officeResolution() }.entries.joinToString("") { (resolution, modes) ->
            val rates = modes.joinToString("") {
                val key = it.officeKey()
                val selected = if (key == state.selectedMode) " selected" else ""
                "<option value=\"$key\"$selected>${it.officeRate()}</option>"
            }
            "<optgroup label=\"$resolution\">$rates</optgroup>"
        }
        return """
            <section><h2>Anzeige</h2>
            <p class="display-signal"><strong>Aktives Signal</strong> $active</p>
            <form method="post" action="/display-output">
              $token
              <label>Ausgabemodus<select id="display-mode" name="mode">
                <option value="auto">Automatisch</option>$options
              </select></label>
              <div id="display-mode-fields" class="monitor-size" hidden>
                <label>Auflösung<select id="display-resolution"></select></label>
                <label>Bildwiederholrate<select id="display-rate"></select></label>
              </div>
              <button>Übernehmen</button>
            </form>
            $rotation
            </section>
            <section><h2>Webseite</h2>
            <form method="post" action="/playback-scroll">
              $token
              <div class="setting-row">
                <label class="check"><input name="scroll" type="checkbox" value="1"${if (settings.pageScrolling) " checked" else ""}>Seite scrollen erlauben</label>
                <button>Speichern</button>
              </div>
            </form>
            </section>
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
        addHeader("Content-Security-Policy", "default-src 'none'; style-src 'self'; script-src 'self'; img-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'")
    }

    companion object {
        private val NOTICE_QUERY = Regex("notice=([a-zA-Z0-9_-]{22})")
        private val ASSET_TYPES = mapOf(
            "/fluxo-logo.png" to "image/png",
            "/player-ui.css" to "text/css; charset=utf-8",
            "/player-ui.js" to "application/javascript; charset=utf-8",
        )
        private val ACTIONS = setOf("/save", "/demo", "/play", "/reload", "/display-rotation",
            "/display-output", "/playback-scroll")
    }
}
