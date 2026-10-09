package com.ridesaathi.app.data.api

import com.ridesaathi.app.domain.model.PlaceCandidate
import org.junit.Assert.*
import org.junit.Test
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.net.HttpURLConnection
import java.net.URL

class OnboardingApiTest {
    @Test fun bootstrapReadsOptionalGooglePhotoUrl() {
        val photoUrl = "https://lh3.googleusercontent.com/example"
        for (value in listOf(photoUrl, null, "")) {
            val response = org.json.JSONObject()
                .put("id", "user-id").put("display_name", "Pilot")
                .put("preferred_language", "en").put("onboarding_step", "completed")
                .put("photo_url", value ?: org.json.JSONObject.NULL)
            val api = OnboardingApi("https://api.example.com", { "token" }, open = {
                Connection(it, 200, response.toString())
            })
            assertEquals(value?.takeIf { it.isNotBlank() }, api.bootstrap("en").photoUrl)
        }
    }

    private class Connection(url: URL, private val status: Int, private val json: String) : HttpURLConnection(url) {
        val output = ByteArrayOutputStream()
        override fun connect() {}
        override fun disconnect() {}
        override fun usingProxy() = false
        override fun getResponseCode() = status
        override fun getInputStream() = ByteArrayInputStream(json.toByteArray())
        override fun getErrorStream() = inputStream
        override fun getOutputStream() = output
    }
    private val suggestion = """{"provider":"ola","suggestions":[{"provider":"ola","provider_place_id":" opaque/id ","primary_text":"Clinic","secondary_text":null,"formatted_address":"Clinic, Hyderabad","latitude":17.4,"longitude":78.5}],"attributions":[{"text":"Credit","url":null}]}"""

    @Test fun autocompleteReturnsCompletePlaceWithoutDetailsRequest() {
        val calls = mutableListOf<Connection>()
        val api = OnboardingApi("https://api.example.com", { "firebase-token" }, open = { url ->
            Connection(url, 200, suggestion).also { calls += it }
        })
        val currentLocation = PlaceCandidate("", 17.4, 78.5)
        assertTrue(api.autocomplete("a", "te", currentLocation).isEmpty())
        assertTrue(calls.isEmpty())
        val predictions = api.autocomplete("  ab  ", "te", currentLocation)
        assertEquals(1, calls.size)
        assertEquals(17.4, predictions.single().latitude, 0.0)
        assertEquals(78.5, predictions.single().longitude, 0.0)
        assertEquals("Clinic, Hyderabad", predictions.single().address)
        assertEquals(" opaque/id ", predictions.single().providerPlaceId)
        assertEquals("firebase-token", calls[0].getRequestProperty("Authorization").removePrefix("Bearer "))
        assertTrue(calls[0].url.query.contains("q=ab"))
        assertTrue(calls[0].url.query.contains("latitude=17.4"))
        assertTrue(calls[0].url.query.contains("longitude=78.5"))
    }

    @Test fun saveUsesServerIdentityAndNeverAutomaticallyRetriesCreation() {
        val calls = mutableListOf<Connection>()
        val api = OnboardingApi("https://api.example.com", { "token" }, open = {
            Connection(it, 503, """{"error":{"code":"SERVICE_UNAVAILABLE"}}""").also { c -> calls += c }
        })
        try { api.save(PlaceCandidate("Address", 17.0, 78.0, "ola", "id"), "Doctor", false, null); fail() }
        catch (error: ApiFailure) { assertEquals("SERVICE_UNAVAILABLE", error.code) }
        assertEquals(1, calls.size)
        assertEquals("POST", calls.single().requestMethod)
        val body = org.json.JSONObject(calls.single().output.toString("UTF-8"))
        assertFalse(body.has("id"))
        assertFalse(body.has("user_id"))
        assertFalse(body.has("onboarding_step"))
        assertEquals("Doctor", body.getString("label"))
    }

    @Test fun dataWritesAndOnboardingAreSeparateRequests() {
        val calls = mutableListOf<Connection>()
        val api = OnboardingApi("https://api.example.com", { "token" }, open = {
            Connection(it, 200, """{"onboarding_step":"home","onboarding_completed_at":null}""").also { c -> calls += c }
        })
        api.step("home")
        assertEquals("PUT", calls.single().requestMethod)
        assertEquals("/v1/user/onboarding", calls.single().url.path)
        assertEquals(setOf("onboarding_step"), org.json.JSONObject(calls.single().output.toString("UTF-8")).keys().asSequence().toSet())
    }


    @Test fun voiceAdmissionPreservesIdempotencyAndPendingSessionIdentity() {
        lateinit var connection: Connection
        val api = OnboardingApi("https://api.example.com", { "token" }, open = {
            Connection(it, 503, """{"error":{"code":"VOICE_SESSION_PENDING","details":{"session_id":"known-session"}}}""")
                .also { c -> connection = c }
        })
        val error = assertThrows(ApiFailure::class.java) {
            api.request("POST", "/v1/voice/sessions", org.json.JSONObject(), "stable-key")
        }
        assertEquals("known-session", error.sessionId)
        assertEquals("stable-key", connection.getRequestProperty("Idempotency-Key"))
        assertEquals(25000, connection.readTimeout)
        assertFalse(connection.instanceFollowRedirects)
    }
}
