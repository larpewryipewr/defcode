package org.defgroup.helium

import android.annotation.SuppressLint
import android.app.Activity
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import android.view.View
import android.view.WindowInsets
import android.webkit.JavascriptInterface
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import kotlin.concurrent.thread

class MainActivity : Activity() {
    private lateinit var web: WebView
    private lateinit var frame: FrameLayout

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        web = WebView(this).apply {
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.allowContentAccess = false
            // Only the bundled page may run here, so only it can reach the bridge.
            webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest) = true
            }
            addJavascriptInterface(Bridge(), "HeliumNative")
        }
        frame = FrameLayout(this).apply {
            setBackgroundColor(Color.parseColor("#0e1414"))
            addView(web)
            setOnApplyWindowInsetsListener { view, insets ->
                if (Build.VERSION.SDK_INT >= 30) {
                    val area = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.ime())
                    view.setPadding(area.left, area.top, area.right, area.bottom)
                } else {
                    @Suppress("DEPRECATION")
                    view.setPadding(insets.systemWindowInsetLeft, insets.systemWindowInsetTop,
                        insets.systemWindowInsetRight, insets.systemWindowInsetBottom)
                }
                insets
            }
        }
        setContentView(frame)
        web.loadUrl("file:///android_asset/index.html")
    }

    private inner class Bridge {
        private val phone = Phone(this@MainActivity)
        @JavascriptInterface fun pair(code: String) = phone.pair(code)
        @JavascriptInterface fun host() = phone.host()
        /** HTTP from native code, so the page needs no CORS and no network access of its own. */
        @JavascriptInterface
        fun post(id: String, url: String, headers: String, body: String) {
            thread {
                var status = 0
                val text = try {
                    val pc = url.startsWith("pc:")
                    val connection = if (pc) phone.open(url.removePrefix("pc:")) else {
                        require(url in listOf("https://api.openai.com/v1/chat/completions",
                            "https://openrouter.ai/api/v1/chat/completions", "https://api.anthropic.com/v1/messages"))
                        URL(url).openConnection() as HttpURLConnection
                    }
                    connection.requestMethod = "POST"
                    connection.instanceFollowRedirects = false
                    connection.connectTimeout = if (pc) 6_000 else 30_000
                    connection.readTimeout = if (url == "pc:usage") 8_000 else 600_000
                    connection.doOutput = true
                    connection.setRequestProperty("content-type", "application/json")
                    val extra = JSONObject(headers)
                    if (!pc) extra.keys().forEach { connection.setRequestProperty(it, extra.getString(it)) }
                    connection.outputStream.use { it.write(body.toByteArray()) }
                    status = connection.responseCode
                    val stream = if (status < 400) connection.inputStream else connection.errorStream
                    stream?.bufferedReader()?.use { it.readText() } ?: ""
                } catch (error: Exception) {
                    JSONObject().put("error", JSONObject().put("message", error.message ?: "Network error")).toString()
                }
                runOnUiThread {
                    web.evaluateJavascript("heliumReply(${JSONObject.quote(id)},$status,${JSONObject.quote(text)})", null)
                }
            }
        }

        @JavascriptInterface
        fun bars(light: Boolean) = runOnUiThread {
            frame.setBackgroundColor(Color.parseColor(if (light) "#f4fbfa" else "#0e1414"))
            @Suppress("DEPRECATION")
            window.decorView.systemUiVisibility =
                if (light) View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR or View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR else 0
        }
    }

    override fun onDestroy() {
        web.destroy()
        super.onDestroy()
    }
}
