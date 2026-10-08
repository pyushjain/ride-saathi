package com.ridesaathi.app.feature.home

import androidx.compose.runtime.*

/** Observable state for the home feature; asynchronous handles stay in its controller. */
@Stable
internal class VoiceUiState {
    var sessionActive by mutableStateOf(false)
    var connecting by mutableStateOf(false)
    var locationBusy by mutableStateOf(false)
    var actionBusy by mutableStateOf(false)
    var statusKey by mutableStateOf("tapSpeak")
    var assistantText by mutableStateOf("")
    var conversation by mutableStateOf<com.ridesaathi.app.data.voice.VoiceConversation?>(null)
    var lastActionRevision = -1L
    var listening by mutableStateOf(false)
    var speaking by mutableStateOf(false)
    var processing by mutableStateOf(false)
    var bargeInAvailable by mutableStateOf(false)
    var speechTranscript by mutableStateOf("")
    var transcriptIsFinal by mutableStateOf(false)
}
