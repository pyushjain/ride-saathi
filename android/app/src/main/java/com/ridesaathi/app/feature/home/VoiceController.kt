package com.ridesaathi.app.feature.home

import com.ridesaathi.app.AppSession
import com.ridesaathi.app.domain.search.DestinationChoices
import com.ridesaathi.app.domain.search.DestinationResolver
import com.ridesaathi.app.domain.search.SearchChoice
import com.ridesaathi.app.domain.search.SpeechText
import com.ridesaathi.app.domain.search.VoiceCommands
import com.ridesaathi.app.domain.search.VoiceDecision
import com.ridesaathi.app.navigation.AppScreen

internal class VoiceController(private val app: AppSession) {
    val state = VoiceUiState()
    private val session = VoiceSessionController(app, state)
    fun toggleListening() = session.toggle()
    fun requestMicrophone() = session.request()
    fun startListening() = session.request()
    fun onResume() = session.onResume()
    fun canListen() = app.screen in listOf(AppScreen.Home, AppScreen.RideConfirmation, AppScreen.DestinationSearch)
    fun prepareForPrompt() { session.end() }
    fun stopListening() { session.end(); app.speechOutput.stop() }
    fun endSession() = stopListening()
    fun close() = session.close()
    fun action(action: String, ref: String? = null) = session.action(action, ref)
    fun refreshLocation() = session.refreshLocation()
    fun openUber() = session.openUber()

    // Retained for typed/manual destination resolution and existing controller tests.
    // Live transcripts are interpreted exclusively by the server ride agent.
    fun handleSpeech(raw: String, interpretedQuery: String? = null): Unit = with(app) {
        if (!canListen() || ride.state.handoffInProgress) return
        if (raw.isBlank()) {
            message = word("speechFailed"); return
        }
        if (screen == AppScreen.DestinationSearch) {
            destination.handleSearchSpeech(raw, interpretedQuery); return
        }
        val decision = if (screen == AppScreen.RideConfirmation) VoiceCommands.decision(raw) else {
            // A place such as “Central bus stop” must not become a stop command.
            val command = SpeechText.tokens(raw).joinToString(" ")
            when {
                DestinationChoices.parse(raw, emptyList()) == SearchChoice.Cancel ||
                        command in listOf(
                    "please stop",
                    "please cancel",
                    "yes cancel",
                    "बंद"
                ) -> VoiceDecision.Cancel

                command in listOf("no", "no thanks", "नहीं", "नही", "मत") -> VoiceDecision.No
                else -> VoiceDecision.Unknown
            }
        }
        if (decision == VoiceDecision.Cancel) {
            ride.cancelRide(); return
        }
        if (screen == AppScreen.RideConfirmation) {
            when (decision) {
                VoiceDecision.Yes -> ride.confirmRide()
                VoiceDecision.No -> destination.returnToChoices()
                else -> message = word("speechFailed")
            }
            return
        }
        if (decision == VoiceDecision.No) {
            message = word("unknown"); return
        }
        resolveDestination(raw, interpretedQuery = interpretedQuery)
    }

    fun resolveDestination(raw: String, queryIsExtracted: Boolean = false, interpretedQuery: String? = null): Unit = with(app) {
        val matched = DestinationResolver.matches(raw, places)
        when (matched.size) {
            0 -> destination.beginDestinationSearch(interpretedQuery ?: raw, extractPhrase = interpretedQuery == null && !queryIsExtracted)
            1 -> ride.choose(matched.first())
            else -> {
                destination.cancelDestinationSearch()
                ride.state.choices = matched; screen = AppScreen.Clarification; message = ""; speak(
                    word("ambiguous")
                )
            }
        }
    }
}
