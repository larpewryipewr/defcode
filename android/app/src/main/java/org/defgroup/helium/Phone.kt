package org.defgroup.helium

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.net.URL
import java.security.KeyStore
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManagerFactory

/** Only the local PC service uses this trust store. System hostname checks stay enabled. */
class Phone(context: Context) {
    private val prefs = context.getSharedPreferences("private-link", Context.MODE_PRIVATE)
    private val alias = "helium-pc-link"
    private val android = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
    private fun secret(): SecretKey {
        (android.getKey(alias, null) as? SecretKey)?.let { return it }
        val gen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        gen.init(KeyGenParameterSpec.Builder(alias,
            KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
        return gen.generateKey()
    }
    private fun decode(s: String) = Base64.decode(s, Base64.NO_WRAP)
    private fun encode(b: ByteArray) = Base64.encodeToString(b, Base64.NO_WRAP)
    private fun parts(s: String): List<String> {
        val p = s.split(":")
        require(p.size == 4 && p[0] == "HC12" && p[2].matches(Regex("[0-9a-f]{64}")))
        val ip = p[1].split(".").map { it.toInt() }
        require(ip.size == 4 && ip.all { it in 0..255 } && ip.joinToString(".") == p[1])
        require(ip[0] == 10 || ip[0] == 192 && ip[1] == 168 ||
            ip[0] == 172 && ip[1] in 16..31 || p[1] == "127.0.0.1")
        return p
    }
    private fun certificate(value: String): X509Certificate {
        val cert = CertificateFactory.getInstance("X.509")
            .generateCertificate(decode(value).inputStream()) as X509Certificate
        cert.checkValidity()
        return cert
    }
    fun pair(raw: String): Boolean = runCatching {
        if (raw.isBlank()) return prefs.edit().clear().commit()
        require(raw.length < 4096)
        val code = raw.filterNot(Char::isWhitespace)
        val p = parts(code)
        certificate(p[3])
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, secret())
        prefs.edit().putString("iv", encode(cipher.iv))
            .putString("code", encode(cipher.doFinal(code.toByteArray())))
            .putString("host", p[1]).commit()
    }.getOrDefault(false)
    fun host() = prefs.getString("host", "") ?: ""
    fun open(path: String): HttpsURLConnection {
        require(path == "usage" || path == "chat/completions")
        val stored = prefs.getString("code", null) ?: error("Подключите телефон к ПК в настройках Helium.")
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE, secret(), GCMParameterSpec(128, decode(prefs.getString("iv", "")!!)))
        val p = parts(String(cipher.doFinal(decode(stored))))
        val trust = KeyStore.getInstance(KeyStore.getDefaultType()).apply {
            load(null, null)
            setCertificateEntry("pc", certificate(p[3]))
        }
        val tm = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm()).apply { init(trust) }
        val tls = SSLContext.getInstance("TLS").apply { init(null, tm.trustManagers, null) }
        return (URL("https://${p[1]}:47821/$path").openConnection(java.net.Proxy.NO_PROXY) as HttpsURLConnection).apply {
            sslSocketFactory = tls.socketFactory
            setRequestProperty("Authorization", "Bearer " + p[2])
        }
    }
}
