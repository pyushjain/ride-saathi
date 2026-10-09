package com.ridesaathi.app.data.api

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.ridesaathi.app.domain.model.PlaceCandidate
import com.ridesaathi.app.domain.model.SavedPlace
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URI
import java.net.URL
import java.net.URLEncoder

class ApiFailure(val status: Int, val code: String, val sessionId: String? = null) : IOException(code)

data class ServerUser(val id: String, val name: String, val language: String, val step: String, val photoUrl: String? = null)

/** Firebase ID tokens are obtained for each request; no mutation is automatically replayed. */
class OnboardingApi(
    baseUrl: String,
    private val token: () -> String,
    allowHttp: Boolean = false,
    private val open: (URL) -> HttpURLConnection = { it.openConnection() as HttpURLConnection }
) {
    private val base = baseUrl.trim().trimEnd('/')
    private val validBase = runCatching {
        val uri = URI(base)
        !uri.host.isNullOrBlank() && uri.rawUserInfo == null && uri.rawQuery == null && uri.rawFragment == null &&
            (uri.scheme == "https" || (allowHttp && uri.scheme == "http"))
    }.getOrDefault(false)
    var attributions by mutableStateOf<List<String>>(emptyList())
        private set

    fun request(method: String, path: String, body: JSONObject? = null, idempotencyKey: String? = null): JSONObject {
        if (!validBase) throw ApiFailure(0, "SERVICE_UNAVAILABLE")
        if (Thread.currentThread().isInterrupted) throw InterruptedException()
        val idToken = token().takeIf { it.isNotBlank() } ?: throw ApiFailure(401, "UNAUTHENTICATED")
        val connection = open(URL(base + path))
        try {
            connection.requestMethod = method
            connection.instanceFollowRedirects = false
            connection.useCaches = false
            connection.connectTimeout = 8_000
            connection.readTimeout = if (path.startsWith("/v1/voice/")) 25_000 else 8_000
            connection.setRequestProperty("Authorization", "Bearer $idToken")
            connection.setRequestProperty("Accept", "application/json")
            idempotencyKey?.let { connection.setRequestProperty("Idempotency-Key", it) }
            if (body != null) {
                val bytes = body.toString().toByteArray(Charsets.UTF_8)
                connection.doOutput = true
                connection.setRequestProperty("Content-Type", "application/json")
                connection.setFixedLengthStreamingMode(bytes.size)
                connection.outputStream.use { it.write(bytes) }
            }
            val status = connection.responseCode
            if (status == 204) return JSONObject()
            val stream = if (status in 200..299) connection.inputStream else connection.errorStream
            val bytes = stream?.use { input ->
                val output = java.io.ByteArrayOutputStream()
                val buffer = ByteArray(4096)
                while (true) {
                    if (Thread.currentThread().isInterrupted) throw InterruptedException()
                    val count = input.read(buffer)
                    if (count < 0) break
                    if (output.size() + count > 1_048_576) throw ApiFailure(502, "INVALID_RESPONSE")
                    output.write(buffer, 0, count)
                }
                output.toByteArray()
            } ?: byteArrayOf()
            if (bytes.size > 1_048_576) throw ApiFailure(502, "INVALID_RESPONSE")
            val response = runCatching { JSONObject(String(bytes, Charsets.UTF_8)) }
                .getOrElse { throw ApiFailure(status, "INVALID_RESPONSE") }
            if (status !in 200..299) {
                val error = response.optJSONObject("error")
                throw ApiFailure(status, error?.optString("code") ?: "INTERNAL_ERROR",
                    error?.optJSONObject("details")?.optString("session_id")?.takeIf { it.isNotBlank() })
            }
            if (Thread.currentThread().isInterrupted) throw InterruptedException()
            return response
        } finally { connection.disconnect() }
    }

    fun bootstrap(language: String) = user(request("POST", "/v1/user", JSONObject().put("preferred_language", language)))
    fun profile(name: String) = user(request("PATCH", "/v1/user/profile", JSONObject().put("display_name", name)))
    fun preferences(language: String) = user(request("PATCH", "/v1/user/preferences", JSONObject().put("preferred_language", language)))
    fun step(step: String) { request("PUT", "/v1/user/onboarding", JSONObject().put("onboarding_step", step)) }
    fun places(): List<SavedPlace> {
        val custom = request("GET", "/v1/user/saved-places").getJSONArray("places")
        val rows = (0 until custom.length()).map { saved(custom.getJSONObject(it), false) }
        val home = try { saved(request("GET", "/v1/user/home"), true) }
            catch (error: ApiFailure) { if (error.code == "HOME_NOT_FOUND") null else throw error }
        return listOfNotNull(home) + rows
    }
    fun save(point: PlaceCandidate, label: String, home: Boolean, id: String?): SavedPlace {
        val body = location(point)
        if (!home) body.put("label", label)
        val path = if (home) "/v1/user/home" else "/v1/user/saved-places" + (id?.let { "/$it" } ?: "")
        return saved(request(if (home) "PUT" else if (id == null) "POST" else "PATCH", path, body), home)
    }
    fun rename(id: String, label: String) = saved(request("PATCH", "/v1/user/saved-places/$id", JSONObject().put("label", label)), false)
    fun delete(id: String) { request("DELETE", "/v1/user/saved-places/$id") }

    fun autocomplete(query: String, language: String, center: PlaceCandidate): List<PlaceCandidate> {
        if (query.trim().length < 2) return emptyList()
        if (!center.latitude.isFinite() || !center.longitude.isFinite() ||
            center.latitude !in -90.0..90.0 || center.longitude !in -180.0..180.0
        ) throw ApiFailure(0, "LOCATION_REQUIRED")
        val params = linkedMapOf("q" to query.trim(), "language" to language.substringBefore('-'))
        params["latitude"] = center.latitude.toString()
        params["longitude"] = center.longitude.toString()
        params["radius_m"] = "50000"
        val response = request("GET", "/v1/places/autocomplete?" + query(params))
        val provider = response.getString("provider")
        val credits = credits(response)
        attributions = credits
        val suggestions = response.getJSONArray("suggestions")
        return (0 until suggestions.length()).map { index ->
            val item = suggestions.getJSONObject(index)
            if (item.getString("provider") != provider) throw ApiFailure(502, "INVALID_RESPONSE")
            val latitude = item.getDouble("latitude")
            val longitude = item.getDouble("longitude")
            if (!latitude.isFinite() || !longitude.isFinite() || latitude !in -90.0..90.0 || longitude !in -180.0..180.0)
                throw ApiFailure(502, "INVALID_RESPONSE")
            PlaceCandidate(
                item.getString("formatted_address"),
                latitude, longitude, provider, item.getString("provider_place_id"), credits
            )
        }
    }
    private fun query(values: Map<String, String>) = values.entries.joinToString("&") {
        URLEncoder.encode(it.key, "UTF-8") + "=" + URLEncoder.encode(it.value, "UTF-8")
    }
    private fun credits(value: JSONObject): List<String> {
        val array = value.getJSONArray("attributions")
        return (0 until array.length()).map { array.getJSONObject(it).getString("text") }
    }
    private fun location(point: PlaceCandidate): JSONObject {
        require(point.latitude.isFinite() && point.longitude.isFinite())
        return JSONObject().put("provider", requireNotNull(point.provider)).put("provider_place_id", requireNotNull(point.providerPlaceId))
            .put("formatted_address", point.address).put("latitude", point.latitude).put("longitude", point.longitude)
    }
    private fun user(value: JSONObject) = ServerUser(value.getString("id"), if (value.isNull("display_name")) "" else value.getString("display_name"),
        value.getString("preferred_language"), value.getString("onboarding_step"),
        value.optString("photo_url").takeIf { it.isNotBlank() && it != "null" })
    private fun saved(value: JSONObject, home: Boolean) = SavedPlace(value.getString("id"), value.getString("label"), emptyList(),
        value.getString("formatted_address"), value.getDouble("latitude"), value.getDouble("longitude"), home,
        value.getString("provider"), value.getString("provider_place_id"))
}
