package com.ridesaathi.app.data.sync

import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Test
import java.net.HttpURLConnection
import java.net.URI
import java.net.URL
import java.security.SecureRandom

/** Opt-in cross-stack check against a disposable local backend/database, never production. */
class ProfileSyncContractTest {
    @Test fun androidClientPersistsToRealBackendAndRejectsStaleUploads() {
        val base = System.getenv("TEST_PROFILE_BASE_URL").orEmpty()
        assumeTrue("Set TEST_PROFILE_BASE_URL to a disposable local backend", base.isNotEmpty())
        require(URI(base).host in listOf("127.0.0.1", "localhost"))
        val token = ByteArray(32).also { SecureRandom().nextBytes(it) }.joinToString("") { "%02x".format(it) }
        fun upload(revision: Long) = ProfileSyncRequest(base, true).upload(token, sampleSnapshot(revision))
        assertEquals(1L, upload(1))
        assertEquals(1L, upload(1))
        assertEquals(2L, upload(2))
        assertEquals(409, assertThrows(SyncFailure::class.java) { upload(1) }.status)
        val conn = URL("$base/v1/me/state").openConnection() as HttpURLConnection
        try {
            conn.connectTimeout = 5000
            conn.readTimeout = 5000
            conn.setRequestProperty("Authorization", "Bearer $token")
            assertEquals(200, conn.responseCode)
            val saved = JSONObject(conn.inputStream.bufferedReader().use { it.readText() })
            assertEquals(2L, saved.getLong("revision"))
            assertEquals("రైడర్", saved.getJSONObject("profile").getString("name"))
            assertEquals("legacy-home", saved.getJSONArray("places").getJSONObject(0).getString("id"))
        } finally { conn.disconnect() }
    }
}
