package com.ridesaathi.app.data.sync

import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URI
import java.net.URL

internal class SyncFailure(val status: Int) : IOException("Profile sync unavailable")

internal class ProfileSyncRequest(
    private val baseUrl: String,
    private val allowHttp: Boolean = false,
    private val open: (URL) -> HttpURLConnection = { it.openConnection() as HttpURLConnection }
) : ProfileTransport {
    @Volatile private var cancelled = false
    @Volatile private var connection: HttpURLConnection? = null

    fun cancel() { cancelled = true; connection?.disconnect() }

    override fun upload(token: String, snapshot: ProfileSnapshot): Long {
        checkActive()
        if (!token.matches(Regex("[0-9a-f]{64}"))) throw SyncFailure(401)
        val base = try { URI(baseUrl.trim().trimEnd('/')) } catch (_: Exception) { throw SyncFailure(0) }
        if (base.host.isNullOrBlank() || base.rawUserInfo != null || base.rawQuery != null || base.rawFragment != null ||
            (base.scheme != "https" && !(allowHttp && base.scheme == "http"))) throw SyncFailure(0)
        val body = snapshot.json().toByteArray(Charsets.UTF_8)
        if (body.size > 512_000) throw SyncFailure(413)
        // Registration is idempotent, including after a timeout or process restart.
        request("$base/v1/installations", "POST", token, byteArrayOf())
        return request("$base/v1/me/state", "PUT", token, body)
    }

    private fun request(url: String, method: String, token: String, body: ByteArray): Long {
        checkActive()
        val conn = open(URL(url))
        connection = conn
        try {
            checkActive()
            conn.requestMethod = method
            conn.connectTimeout = 10_000
            conn.readTimeout = 15_000
            conn.instanceFollowRedirects = false
            conn.useCaches = false
            conn.doOutput = true
            conn.setRequestProperty("Authorization", "Bearer $token")
            conn.setRequestProperty("Content-Type", "application/json")
            conn.setRequestProperty("Accept", "application/json")
            conn.setFixedLengthStreamingMode(body.size)
            conn.outputStream.use { it.write(body) }
            checkActive()
            if (conn.responseCode != 200) throw SyncFailure(conn.responseCode)
            val output = ByteArrayOutputStream()
            conn.inputStream.use { input ->
                val buffer = ByteArray(1024)
                while (true) {
                    checkActive()
                    val count = input.read(buffer)
                    if (count < 0) break
                    if (output.size() + count > 4096) throw SyncFailure(502)
                    output.write(buffer, 0, count)
                }
            }
            checkActive()
            return try {
                val revision = JSONObject(output.toString("UTF-8")).get("revision")
                if (revision !is Long && revision !is Int) throw SyncFailure(502)
                (revision as Number).toLong().also {
                    if (it < 0) throw SyncFailure(502)
                }
            } catch (_: Exception) { throw SyncFailure(502) }
        } finally { conn.disconnect(); connection = null }
    }

    private fun checkActive() {
        if (cancelled || Thread.currentThread().isInterrupted) throw SyncFailure(499)
    }
}
