package com.ridesaathi.app.data.api

import java.net.HttpURLConnection
import java.net.URL
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class OnboardingApiTest {
    private class Connection(url: URL, val status: Int, val body: String) : HttpURLConnection(url) {
        val written = ByteArrayOutputStream()
        override fun connect() {}
        override fun disconnect() {}
        override fun usingProxy() = false
        override fun getResponseCode() = status
        override fun getInputStream() = ByteArrayInputStream(body.toByteArray())
        override fun getErrorStream() = getInputStream()
        override fun getOutputStream() = written
    }
    @Test fun refreshesOnceAndPreservesMutation() {
        val calls = mutableListOf<Connection>()
        val refresh = mutableListOf<Boolean>()
        val api = OnboardingApi("https://example.test", { force -> refresh += force; if (force) "fresh" else "expired" }, open = { url ->
            Connection(url, if (calls.isEmpty()) 401 else 200, "{\"ok\":true}").also { calls += it }
        })
        assertTrue(api.request("PUT", "/v1/user/home", JSONObject().put("latitude", 17)).getBoolean("ok"))
        assertEquals(listOf(false, true), refresh)
        assertEquals("Bearer fresh", calls.last().getRequestProperty("Authorization"))
        assertEquals(calls.first().written.toString(), calls.last().written.toString())
        assertFalse(calls.last().instanceFollowRedirects)
    }
    @Test fun stopsAfterSecondUnauthorized() {
        var requests = 0
        val api = OnboardingApi("https://example.test", { "invalid" }, open = { url -> requests++; Connection(url, 401, "{\"error\":{\"code\":\"UNAUTHENTICATED\"}}") })
        try { api.request("GET", "/v1/user"); fail() } catch (failure: ApiFailure) { assertEquals(401, failure.status) }
        assertEquals(2, requests)
    }
    @Test fun rejectsInsecureBaseBeforeFetchingToken() {
        val api = OnboardingApi("http://example.test", { fail("token must not be obtained"); "" })
        try { api.request("GET", "/v1/user"); fail() } catch (failure: ApiFailure) { assertEquals(0, failure.status) }
    }
}
