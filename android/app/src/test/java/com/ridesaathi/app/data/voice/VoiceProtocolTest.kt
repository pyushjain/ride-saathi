package com.ridesaathi.app.data.voice

import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import java.time.Instant
import java.util.UUID

class VoiceProtocolTest {
    private val session = UUID.randomUUID().toString()
    private fun event(type: String, sequence: Long = 1, revision: Long = 1, generation: Long = 1) =
        JSONObject().put("version", 1).put("session_id", session).put("turn_id", "turn")
            .put("type", type).put("sequence", sequence).put("revision", revision).put("generation", generation)
    @Test fun outOfOrderChunksReassembleAndFinalCannotReopen() {
        val reducer = VoiceEvents(session)
        val chunk = event("transcript.final").put("chunk_count", 2)
        assertNull(reducer.accept(chunk.put("chunk_index", 1).put("text", "hospital").toString()))
        val final = reducer.accept(chunk.put("chunk_index", 0).put("text", "go to ").toString())
        assertEquals("go to hospital", final!!.getString("text"))
        assertNull(reducer.accept(event("transcript.partial", revision = 2).put("text", "late").toString()))
        assertNull(reducer.accept(chunk.toString()))
        assertNotNull(reducer.accept(event("turn.started", sequence = 3).toString()))
        assertNull(reducer.accept(event("transcript.final", sequence = 2).put("text", "old turn").toString()))
    }
    @Test fun malformedAndForeignEnvelopesAreIgnored() {
        val reducer = VoiceEvents(session)
        assertNull(reducer.accept("not json"))
        assertNull(reducer.accept(event("turn.started").put("session_id", "other").toString()))
        assertNull(reducer.accept(event("transcript.partial").put("chunk_count", 65).put("chunk_index", 0).put("text", "bad").toString()))
        assertNull(reducer.accept(event("transcript.partial").put("chunk_count", 1).put("chunk_index", 1).put("text", "bad").toString()))
    }
    @Test fun playbackHasIndependentClockAndSupersededAudioCannotReactivateUi() {
        val reducer = VoiceEvents(session)
        assertNotNull(reducer.accept(event("assistant.started", 2, 1).toString()))
        assertNotNull(reducer.accept(event("assistant.interrupted", 2, 2).toString()))
        assertNull(reducer.accept(event("assistant.started", 2, 1).toString()))
        reducer.advance(3)
        assertNull(reducer.accept(event("assistant.completed", 2, 3, 1).toString()))
        assertNotNull(reducer.accept(event("transcript.final", 3, 1).put("text", "new").toString()))
        assertNotNull(reducer.accept(event("assistant.started", 4, 1, 3).toString()))
    }
    @Test fun recoveredFinalRejectsDelayedLivePartialAndDuplicateStart() {
        val reducer = VoiceEvents(session)
        reducer.restoreTranscript(5)
        assertNull(reducer.accept(event("transcript.partial", 5, 9).put("text", "late").toString()))
        assertNull(reducer.accept(event("turn.started", 5).toString()))
        assertNull(reducer.accept(event("turn.started", 4).toString()))
        assertNotNull(reducer.accept(event("turn.started", 6).toString()))
        assertNull(reducer.accept(event("turn.started", 6).toString()))
    }
    private fun credentials(url: String) = JSONObject().put("id", session).put("transport",
        JSONObject().put("type", "daily").put("room_url", url).put("token", "private-meeting-token")
            .put("expires_at", Instant.now().plusSeconds(120).toString()))
    @Test fun credentialsOnlyAllowPrivateTokenToDailyHttpsOrigin() {
        assertEquals(session, VoiceCredentials(credentials("https://ride.daily.co/room")).id)
        listOf("http://ride.daily.co/room", "https://ride.daily.co.evil.com/room", "https://user@ride.daily.co/room", "https://ride.daily.co/room?token=oops").forEach {
            assertThrows(IllegalArgumentException::class.java) { VoiceCredentials(credentials(it)) }
        }
        val expired = credentials("https://ride.daily.co/room")
        expired.getJSONObject("transport").put("expires_at", Instant.now().minusSeconds(1).toString())
        assertThrows(IllegalArgumentException::class.java) { VoiceCredentials(expired) }
    }
    @Test fun handoffOnlyAcceptsUnexpiredUberUrls() {
        val now = Instant.now()
        val handoff = JSONObject().put("provider", "uber").put("app_url", "uber://riderequest?action=setPickup")
            .put("web_url", "https://m.uber.com/ul/?action=setPickup").put("expires_at", now.plusSeconds(60).toString())
        assertTrue(validUberHandoff(handoff, now))
        assertFalse(validUberHandoff(handoff, now.plusSeconds(61)))
        handoff.put("web_url", "https://m.uber.com.evil.com/")
        assertFalse(validUberHandoff(handoff, now))
        handoff.put("web_url", "https://m.uber.com/").put("app_url", "intent://riderequest")
        assertFalse(validUberHandoff(handoff, now))
    }
}
