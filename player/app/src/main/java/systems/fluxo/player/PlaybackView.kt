package systems.fluxo.player

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Color
import android.net.http.SslError
import android.os.Message
import android.util.Base64
import android.view.ActionMode
import android.view.Display
import android.view.View
import android.webkit.PermissionRequest
import android.webkit.RenderProcessGoneDetail
import android.webkit.SslErrorHandler
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import org.json.JSONObject

@SuppressLint("ViewConstructor") // Constructed exclusively by PlayerActivity with a validated address.
internal class PlaybackView(
    context: Context,
    val address: StartAddress,
    private val callbacks: Callbacks,
    private val lockViewport: Boolean,
    private val externalHosts: Set<String>? = null,
    private val restrictToOrigin: Boolean = false,
) : WebView(context) {
    interface Callbacks {
        fun loaded(view: PlaybackView)
        fun failed(view: PlaybackView, reason: Int, vararg arguments: Any)
        fun enterVideo(view: View)
        fun exitVideo()
    }

    private var video: WebChromeClient.CustomViewCallback? = null
    private var loaded = false
    private var failed = false
    private var pageScrolling = false
    private var lastMainUrl = address.url
    private var navigationAddress = address

    init {
        setBackgroundColor(Color.WHITE)
        isVerticalScrollBarEnabled = false
        isHorizontalScrollBarEnabled = false
        if (lockViewport) {
            overScrollMode = OVER_SCROLL_NEVER
            setOnLongClickListener { true }
        }
        configureSettings()
        val atStart = WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)
        fun asset(name: String) = context.assets.open(name).bufferedReader().use { it.readText() }
        val touchScript = if (lockViewport) asset("kiosk-touch.js") else null
        if (atStart && touchScript != null) {
            // Static gesture rules only, including embedded playback. No native bridge.
            WebViewCompat.addDocumentStartJavaScript(this, touchScript, setOf("*"))
        }
        val screenScript = if (address.url == DEMO_URL) null else {
            val font = context.assets.open("inter.woff2").use { Base64.encodeToString(it.readBytes(), Base64.NO_WRAP) }
            val css = (asset("player-ui.css").substringBefore(":root").replace("./inter.woff2", "data:font/woff2;base64,$font")
                + asset("screen.css")).replace("Fluxo Inter", "Fluxo Screen")
            asset("screen.js").replace("__SCREEN_CSS__", JSONObject.quote(css))
        }
        if (atStart && screenScript != null) {
            WebViewCompat.addDocumentStartJavaScript(this, screenScript, setOf(address.originUrl().removeSuffix("/")))
        }
        webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                if (!request.isForMainFrame) return false
                if (!permits(request)) {
                    if (!loaded) reportFailure(R.string.state_origin)
                    return true
                }
                val url = request.url.toString()
                if (navigationAddress.allows(url)) return false
                if (!loaded && !failed && request.isRedirect && address.url != DEMO_URL) {
                    navigationAddress.startRedirect(url)?.let {
                        navigationAddress = it
                        return false
                    }
                }
                if (!loaded) reportFailure(R.string.state_origin)
                return true
            }

            override fun onPageStarted(view: WebView, url: String, favicon: android.graphics.Bitmap?) {
                lastMainUrl = url
            }

            override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? {
                if (!permits(request)) {
                    return WebResourceResponse("text/plain", "utf-8", 403, "Host not allowed",
                        emptyMap(), "".byteInputStream())
                }
                if (address.url != DEMO_URL || request.url.toString() != DEMO_URL) return null
                val html = context.assets.open("demo.html").bufferedReader().use { it.readText() }
                val video = context.assets.open("demo.mp4").use { Base64.encodeToString(it.readBytes(), Base64.NO_WRAP) }
                val demo = html.replace("__FLUXO_DEMO_MP4__", video)
                return WebResourceResponse("text/html", "utf-8", demo.byteInputStream())
            }

            override fun onPageFinished(view: WebView, url: String) {
                if (failed || !navigationAddress.allows(url) || url != lastMainUrl) return
                if (!atStart && touchScript != null) evaluateJavascript(touchScript, null)
                if (!atStart && screenScript != null && address.allows(url)) evaluateJavascript(screenScript, null)
                if (lockViewport) {
                    updateScrollPolicy { reportLoaded(url) }
                } else reportLoaded(url)
            }

            override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
                if (!request.isForMainFrame) return
                val reason = if (error.errorCode == ERROR_FAILED_SSL_HANDSHAKE) R.string.state_tls
                    else R.string.state_unreachable
                reportFailure(reason)
            }

            override fun onReceivedHttpError(view: WebView, request: WebResourceRequest, response: WebResourceResponse) {
                if (request.isForMainFrame) reportFailure(R.string.state_http, response.statusCode)
            }

            override fun onReceivedSslError(view: WebView, handler: SslErrorHandler, error: SslError) {
                handler.cancel()
                if (error.url == lastMainUrl || error.url == navigationAddress.url) reportFailure(R.string.state_tls)
            }

            override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
                callbacks.failed(this@PlaybackView, R.string.state_renderer)
                return true
            }
        }
        webChromeClient = object : WebChromeClient() {
            override fun onPermissionRequest(request: PermissionRequest) = request.deny()

            override fun onCreateWindow(view: WebView, isDialog: Boolean, isUserGesture: Boolean, resultMsg: Message): Boolean = false

            override fun onShowCustomView(view: View, callback: CustomViewCallback) {
                if (video != null) {
                    callback.onCustomViewHidden()
                    return
                }
                video = callback
                callbacks.enterVideo(view)
            }

            override fun onHideCustomView() {
                closeVideo()
            }
        }
    }

    private fun permits(request: WebResourceRequest): Boolean {
        val hosts = externalHosts ?: return !restrictToOrigin || address.allows(request.url.toString())
        val uri = request.url
        return uri.scheme == "https" && uri.port in listOf(-1, 443) &&
            uri.host?.lowercase()?.let(hosts::contains) == true
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun configureSettings() {
        settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            mediaPlaybackRequiresUserGesture = false
            mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
            allowFileAccess = false
            allowContentAccess = false
            javaScriptCanOpenWindowsAutomatically = false
            setSupportMultipleWindows(false)
            setSupportZoom(false)
            builtInZoomControls = false
        }
    }

    // A mouse can request the native selection toolbar without a touch long press.
    override fun startActionMode(callback: ActionMode.Callback, type: Int): ActionMode? =
        if (lockViewport) null else super.startActionMode(callback, type)

    fun start() = loadUrl(address.url)

    fun setPageScrolling(enabled: Boolean) {
        pageScrolling = enabled && address.url != DEMO_URL
        if (lockViewport && loaded) updateScrollPolicy()
    }

    private fun updateScrollPolicy(after: (() -> Unit)? = null) {
        val script = if (pageScrolling) UNLOCK_VIEWPORT_SCRIPT else LOCK_VIEWPORT_SCRIPT
        evaluateJavascript(script) { after?.invoke() }
    }

    fun updateDemoResolution(mode: Display.Mode?) {
        if (mode == null || address.url != DEMO_URL || url != DEMO_URL) return
        evaluateJavascript("window.setOutputResolution(${mode.physicalWidth}, ${mode.physicalHeight})", null)
    }

    fun closeVideo(): Boolean {
        val callback = video ?: return false
        video = null
        callbacks.exitVideo()
        callback.onCustomViewHidden()
        return true
    }

    private fun reportLoaded(url: String) {
        if (loaded || failed || url != lastMainUrl) return
        loaded = true
        callbacks.loaded(this)
    }

    private fun reportFailure(reason: Int, vararg arguments: Any) {
        if (failed) return
        failed = true
        callbacks.failed(this, reason, *arguments)
    }

    companion object {
        const val DEMO_URL = "https://player-demo.fluxo.invalid/"

        private const val LOCK_VIEWPORT_SCRIPT = """
            (() => {
                const root = document.documentElement;
                const style = root.style;
                const locked = {'overflow': 'hidden', 'touch-action': 'none'};
                if (!root.__fluxoViewportStyles) {
                    root.__fluxoViewportStyles = Object.keys(locked).map(key =>
                        [key, style.getPropertyValue(key), style.getPropertyPriority(key)]);
                }
                Object.entries(locked).forEach(([key, value]) => style.setProperty(key, value, 'important'));
            })();
        """
        private const val UNLOCK_VIEWPORT_SCRIPT = """
            (() => {
                const root = document.documentElement;
                if (root.__fluxoViewportStyles) {
                    root.__fluxoViewportStyles.forEach(([key, value, priority]) => root.style.setProperty(key, value, priority));
                }
                delete root.__fluxoViewportStyles;
            })();
        """
    }
}
