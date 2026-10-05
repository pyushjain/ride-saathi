package com.ridesaathi.app.data.sync

import com.ridesaathi.app.domain.model.Profile
import com.ridesaathi.app.domain.model.SavedPlace
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL

internal fun sampleSnapshot(revision: Long = 1) = ProfileSnapshot(revision,
    Profile("రైడర్", "te", true, true, false),
    listOf(SavedPlace("legacy-home", "Home", listOf("ఇల్లు"), "Private address", 17.4, 78.4, true)))

class ProfileSyncTest {
    private class Store : ProfileSyncStore {
        var current = sampleSnapshot()
        var acknowledged = 0L
        override fun snapshot() = current
        override fun acknowledgedRevision() = acknowledged
        override fun token() = "ab".repeat(32)
        override fun acknowledge(revision: Long) { acknowledged = maxOf(acknowledged, revision) }
    }

    @Test fun preservesEditsMadeDuringUploadAndSkipsCleanState() {
        val store = Store()
        var calls = 0
        val sync = SyncOnce(store) { _, sent ->
            calls++
            store.current = sampleSnapshot(2)
            sent.revision
        }
        assertFalse(sync.run())
        assertEquals(1L, store.acknowledged)
        assertTrue(sync.run())
        assertEquals(2L, store.acknowledged)
        assertTrue(sync.run())
        assertEquals(2, calls)
    }

    @Test fun offlineAndWrongAcknowledgementsKeepDataPending() {
        val store = Store()
        assertThrows(IOException::class.java) { SyncOnce(store) { _, _ -> throw IOException() }.run() }
        assertEquals(0L, store.acknowledged)
        assertThrows(SyncFailure::class.java) { SyncOnce(store) { _, _ -> 2 }.run() }
        assertEquals(0L, store.acknowledged)
        assertTrue(SyncOnce(store) { _, state -> state.revision }.run())
    }

    private class Connection(url: URL, val status: Int = 200, val response: String = """{"revision":1}""") : HttpURLConnection(url) {
        val body = ByteArrayOutputStream()
        var disconnected = false
        override fun connect() = Unit
        override fun disconnect() { disconnected = true }
        override fun usingProxy() = false
        override fun getOutputStream() = body
        override fun getInputStream() = ByteArrayInputStream(response.toByteArray())
        override fun getResponseCode() = status
    }

    @Test fun authenticatesRegistrationAndAtomicSnapshotWithoutRedirects() {
        val calls = mutableListOf<Connection>()
        val request = ProfileSyncRequest("https://backend.example/") { url -> Connection(url).also { calls += it } }
        assertEquals(1L, request.upload("ab".repeat(32), sampleSnapshot()))
        assertEquals(listOf("/v1/installations", "/v1/me/state"), calls.map { it.url.path })
        assertEquals(listOf("POST", "PUT"), calls.map { it.requestMethod })
        calls.forEach {
            assertEquals("Bearer " + "ab".repeat(32), it.getRequestProperty("Authorization"))
            assertNull(it.url.query)
            assertFalse(it.instanceFollowRedirects)
            assertFalse(it.useCaches)
            assertTrue(it.disconnected)
        }
        val sent = JSONObject(calls[1].body.toString("UTF-8"))
        assertEquals("రైడర్", sent.getJSONObject("profile").getString("name"))
        assertEquals("legacy-home", sent.getJSONArray("places").getJSONObject(0).getString("id"))
        assertEquals(1L, sent.getLong("revision"))
    }

    @Test fun refusesUnsafeEndpointsAndCancelledRequestsBeforeSendingSecret() {
        var opened = 0
        val open: (URL) -> HttpURLConnection = { opened++; Connection(it) }
        for (url in listOf("", "http://backend.example", "https://user:password@backend.example", "https://backend.example?secret=x")) {
            assertThrows(SyncFailure::class.java) { ProfileSyncRequest(url, open = open).upload("ab".repeat(32), sampleSnapshot()) }
        }
        val request = ProfileSyncRequest("https://backend.example", open = open)
        request.cancel()
        assertThrows(SyncFailure::class.java) { request.upload("ab".repeat(32), sampleSnapshot()) }
        assertEquals(0, opened)
    }

    @Test fun neverFollowsRedirectsOrIncludesErrorBodyInExceptions() {
        for (status in listOf(302, 401, 409, 429, 503)) {
            val request = ProfileSyncRequest("https://backend.example") { url -> Connection(url, status, "private address or token") }
            val error = assertThrows(SyncFailure::class.java) { request.upload("ab".repeat(32), sampleSnapshot()) }
            assertEquals(status, error.status)
            assertEquals("Profile sync unavailable", error.message)
        }
    }

    @Test fun rejectsMalformedAndOversizedAcknowledgements() {
        for (body in listOf("{}", """{"revision":-1}""", """{"revision":1.5}""", """{"revision":"1"}""", "x".repeat(4097))) {
            val request = ProfileSyncRequest("https://backend.example") { url -> Connection(url, response = body) }
            assertThrows(SyncFailure::class.java) { request.upload("ab".repeat(32), sampleSnapshot()) }
        }
    }
}
