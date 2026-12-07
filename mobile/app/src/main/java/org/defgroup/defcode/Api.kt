package org.defgroup.defcode

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.net.HttpURLConnection
import java.net.URI
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import org.json.JSONArray
import org.json.JSONObject

internal fun java.io.InputStream.readBounded(limit: Int): ByteArray {
    val result = java.io.ByteArrayOutputStream()
    val buffer = ByteArray(4096)
    while (result.size() < limit) {
        val count = read(buffer, 0, minOf(buffer.size, limit - result.size()))
        if (count < 0) break
        result.write(buffer, 0, count)
    }
    return result.toByteArray()
}

internal fun endpoint(input: String): String {
    val uri = URI(input.trim().trimEnd('/'))
    require(uri.scheme.equals("https", true) && uri.host != null &&
        uri.userInfo == null && uri.query == null && uri.fragment == null) { "Enter an HTTPS API URL." }
    return uri.toString()
}

internal class Credentials(context: Context) {
    private val prefs = context.getSharedPreferences("secure", Context.MODE_PRIVATE)

    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        return store.getKey("defcode-api", null) as? SecretKey
            ?: KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").run {
                init(KeyGenParameterSpec.Builder("defcode-api", KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
                generateKey()
            }
    }

    fun save(scope: String, value: String) {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, key())
        cipher.updateAAD(scope.toByteArray())
        val encoded = Base64.encodeToString(cipher.iv + cipher.doFinal(value.toByteArray()), Base64.NO_WRAP)
        check(prefs.edit().putString(scope, encoded).commit()) { "Could not save credentials." }
    }

    fun get(scope: String): String {
        val stored = prefs.getString(scope, null) ?: return ""
        val bytes = Base64.decode(stored, Base64.NO_WRAP)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, bytes.copyOfRange(0, 12)))
        cipher.updateAAD(scope.toByteArray())
        return cipher.doFinal(bytes.copyOfRange(12, bytes.size)).decodeToString()
    }

    fun remove(scope: String) { prefs.edit().remove(scope).apply() }
}

internal class Api(private val url: String, private val token: String, private val free: Boolean) {
    @Volatile private var connection: HttpURLConnection? = null
    @Volatile private var cancelled = false

    fun cancel() { cancelled = true; connection?.disconnect() }

    private fun <T> request(path: String, body: JSONObject? = null, read: (java.io.InputStream) -> T): T {
        val conn = URI(endpoint(url) + path).toURL().openConnection() as HttpURLConnection
        conn.instanceFollowRedirects = false
        conn.connectTimeout = 12_000
        conn.readTimeout = 30_000
        if (token.isNotEmpty()) conn.setRequestProperty("Authorization", "Bearer $token")
        connection = conn
        try {
            check(!cancelled) { "Cancelled" }
            if (body != null) {
                conn.requestMethod = "POST"
                conn.setRequestProperty("Content-Type", "application/json")
                conn.doOutput = true
                conn.outputStream.use { it.write(body.toString().toByteArray()) }
            }
            check(conn.responseCode in 200..299) {
                val detail = conn.errorStream?.use { it.readBounded(4096).decodeToString() }.orEmpty()
                val reason = runCatching { JSONObject(detail).getJSONObject("error").getString("message") }.getOrNull()
                "HTTP ${conn.responseCode}${reason?.let { ": $it" }.orEmpty()}"
            }
            return conn.inputStream.use(read)
        } finally {
            conn.disconnect()
            connection = null
        }
    }

    fun usage(): JSONObject = request("/v1/usage") { JSONObject(it.readBounded(32768).decodeToString()) }

    fun chat(model: String, history: List<Pair<String, String>>, maxTokens: Int, onText: (String) -> Unit): String {
        val messages = JSONArray()
        history.forEach { (role, text) -> messages.put(JSONObject().put("role", role).put("content", text)) }
        val payload = JSONObject().put("model", model).put("messages", messages)
            .put("max_tokens", maxTokens).put("stream", true)
        if (free) payload.put("stream_options", JSONObject().put("include_usage", true))
        return request(if (free) "/v1/chat/completions" else "/chat/completions", payload) { stream ->
            var usage = ""
            var finished = false
            stream.bufferedReader(Charsets.UTF_8).useLines { lines ->
                for (line in lines) {
                    if (cancelled) break
                    if (!line.startsWith("data:")) continue
                    val value = line.substringAfter(":").trim()
                    if (value == "[DONE]") { finished = true; break }
                    val event = JSONObject(value)
                    event.optJSONObject("error")?.let { error(it.optString("message")) }
                    event.optJSONObject("usage")?.let { usage = "${it.optInt("total_tokens")} tokens" }
                    val delta = event.optJSONArray("choices")?.optJSONObject(0)?.optJSONObject("delta")?.optString("content").orEmpty()
                    if (delta.isNotEmpty()) onText(delta)
                }
            }
            check(finished || cancelled) { "Generation ended before completion." }
            usage
        }
    }
}
