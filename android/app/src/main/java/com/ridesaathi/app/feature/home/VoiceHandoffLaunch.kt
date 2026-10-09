package com.ridesaathi.app.feature.home

import com.ridesaathi.app.data.voice.VoiceConversation
import com.ridesaathi.app.data.voice.validUberHandoff
import java.time.Instant

/** Attempt each confirmed handoff once; failed launches remain manually retryable. */
internal class VoiceHandoffLaunch {
    private val attempted = mutableSetOf<String>()

    fun claim(conversation: VoiceConversation, now: Instant = Instant.now()): Boolean {
        if (conversation.processing || conversation.phase != "HANDOFF_READY") return false
        val handoff = conversation.handoff ?: return false
        val id = handoff.optString("id")
        if (id.isBlank() || !validUberHandoff(handoff, now)) return false
        return attempted.add(id)
    }

    fun reset() = attempted.clear()
}
