package com.ridesaathi.app.feature.home

import com.ridesaathi.app.data.voice.VoiceConversation
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import java.time.Instant

class VoiceHandoffLaunchTest {
    private val now = Instant.parse("2026-10-08T12:00:00Z")
    private fun ready(id: String = "handoff") = VoiceConversation(4, 2, "HANDOFF_READY", false,
        emptyList(), null, JSONObject().put("id", id).put("provider", "uber")
            .put("app_url", "uber://riderequest?action=setPickup")
            .put("web_url", "https://m.uber.com/ul/?action=setPickup")
            .put("expires_at", now.plusSeconds(60).toString()))

    @Test fun confirmationOpensOnceDespiteRepeatedPolls() {
        val launch = VoiceHandoffLaunch()
        assertTrue(launch.claim(ready(), now))
        repeat(3) { assertFalse(launch.claim(ready(), now)) }
        assertTrue(launch.claim(ready("replacement"), now))
    }

    @Test fun selectionAndPendingPickupNeverLaunch() {
        val launch = VoiceHandoffLaunch()
        for (phase in listOf("AWAITING_SELECTION", "AWAITING_CONFIRMATION", "WAITING_FOR_LOCATION")) {
            assertFalse(launch.claim(ready().copy(phase = phase), now))
        }
        assertFalse(launch.claim(ready().copy(processing = true), now))
        // A completed pickup refresh resumes the already-confirmed handoff.
        assertTrue(launch.claim(ready(), now))
    }

    @Test fun missingExpiredAndForeignHandoffsNeverLaunch() {
        val launch = VoiceHandoffLaunch()
        assertFalse(launch.claim(ready().copy(handoff = null), now))
        assertFalse(launch.claim(ready(""), now))
        assertFalse(launch.claim(ready(), now.plusSeconds(61)))
        val foreign = ready()
        foreign.handoff!!.put("web_url", "https://example.com/")
        assertFalse(launch.claim(foreign, now))
        assertTrue(launch.claim(ready(), now))
    }

    @Test fun endingSessionResetsLaunchState() {
        val launch = VoiceHandoffLaunch()
        assertTrue(launch.claim(ready(), now))
        launch.reset()
        assertTrue(launch.claim(ready(), now))
    }
}
