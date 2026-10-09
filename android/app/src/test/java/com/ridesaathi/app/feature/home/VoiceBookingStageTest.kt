package com.ridesaathi.app.feature.home

import com.ridesaathi.app.data.voice.VoiceConversation
import org.junit.Assert.*
import org.junit.Test

class VoiceBookingStageTest {
    @Test fun startupAndThinkingStayOnBooking() {
        val state = VoiceUiState().apply { connecting = true; sessionActive = true }
        assertEquals(VoiceBookingStage.Booking, state.stage)
        state.connecting = false
        state.processing = true
        assertEquals(VoiceBookingStage.Booking, state.stage)
    }

    @Test fun pendingActionKeepsConfirmationVisibleButNotActionable() {
        val state = VoiceUiState().apply {
            displayedConversation = VoiceConversation(1, 1, "AWAITING_CONFIRMATION", false, emptyList(), null, null)
            processing = true
            actionBusy = true
        }
        assertEquals(VoiceBookingStage.Confirmation, state.stage)
        assertNull(state.conversation)
        // An intermediate processing snapshot must not introduce a fourth screen.
        state.conversation = VoiceConversation(2, 2, "AWAITING_DESTINATION", true, emptyList(), null, null)
        assertEquals(VoiceBookingStage.Confirmation, state.stage)
    }

    @Test fun onlyThreeViewsCoverEveryPhase() {
        assertEquals(3, VoiceBookingStage.entries.size)
        for ((phase, expected) in mapOf(
            "AWAITING_DESTINATION" to VoiceBookingStage.Booking,
            "AWAITING_SELECTION" to VoiceBookingStage.Selection,
            "AWAITING_CONFIRMATION" to VoiceBookingStage.Confirmation,
            "WAITING_FOR_LOCATION" to VoiceBookingStage.Confirmation,
            "HANDOFF_READY" to VoiceBookingStage.Confirmation
        )) assertEquals(expected, voiceBookingStage(phase))
    }
}
