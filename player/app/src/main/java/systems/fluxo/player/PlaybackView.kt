package systems.fluxo.player

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Color
import android.net.http.SslError
import android.os.Message
import android.util.Base64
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

@SuppressLint("ViewConstructor") // Constructed exclusively by PlayerActivity with a validated address.
internal class PlaybackView(
    context: Context,
    val address: StartAddress,
    private val callbacks: Callbacks,
    private val lockViewport: Boolean,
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
    private var lastMainUrl = address.url
    private var navigationAddress = address

    init {
        setBackgroundColor(Color.WHITE)
        if (lockViewport) {
            overScrollMode = OVER_SCROLL_NEVER
            setOnLongClickListener { true }
        }
        configureSettings()
        webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                if (!request.isForMainFrame) return false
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
                if (address.url != DEMO_URL || request.url.toString() != DEMO_URL) return null
                val html = context.assets.open("demo.html").bufferedReader().use { it.readText() }
                val video = context.assets.open("demo.mp4").use { Base64.encodeToString(it.readBytes(), Base64.NO_WRAP) }
                val demo = html.replace("__FLUXO_DEMO_MP4__", video)
                return WebResourceResponse("text/html", "utf-8", demo.byteInputStream())
            }

            override fun onPageFinished(view: WebView, url: String) {
                if (failed || !navigationAddress.allows(url) || url != lastMainUrl) return
                if (lockViewport) {
                    // Keep the document fixed to the display while preserving scrollable controls inside it.
                    evaluateJavascript(LOCK_VIEWPORT_SCRIPT) { reportLoaded(url) }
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

    fun start() = loadUrl(address.url)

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
            document.documentElement.style.setProperty('overflow', 'hidden', 'important');
            document.documentElement.style.setProperty('touch-action', 'none', 'important');
        """
    }
}
