package com.ridesaathi.app.feature.home

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp

/** Speech and touch share the same server confirmation state; neither can book a ride. */
@Composable
internal fun VoiceConversationCard(state: VoiceUiState, word: (String) -> String,
    action: (String, String?) -> Unit, refresh: () -> Unit, openUber: () -> Unit) {
    if (!state.sessionActive && state.assistantText.isBlank()) return
    Card(Modifier.fillMaxWidth().padding(horizontal = 24.dp)) {
        Column(Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text("Ride Saathi", style = MaterialTheme.typography.titleMedium)
            if (state.assistantText.isNotBlank()) Text(state.assistantText,
                style = MaterialTheme.typography.titleLarge,
                modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite })
            if (state.connecting || state.processing || state.actionBusy || state.locationBusy) LinearProgressIndicator(Modifier.fillMaxWidth())
            val conversation = state.conversation
            val enabled = state.sessionActive && !state.processing && !state.actionBusy && conversation?.processing == false
            if (conversation?.phase == "AWAITING_SELECTION") conversation.candidates.forEach { place ->
                OutlinedButton(onClick = { action("SELECT_CANDIDATE", place.ref) }, enabled = enabled, modifier = Modifier.fillMaxWidth()) {
                    Column(Modifier.fillMaxWidth()) {
                        Text(place.name, style = MaterialTheme.typography.titleMedium)
                        Text(place.address, style = MaterialTheme.typography.bodyMedium)
                    }
                }
            }
            conversation?.selected?.let { Text(it.address, style = MaterialTheme.typography.bodyMedium) }
            if (conversation?.phase == "AWAITING_CONFIRMATION") {
                Button(onClick = { action("CONFIRM_DESTINATION", null) }, enabled = enabled, modifier = Modifier.fillMaxWidth()) { Text(word("voiceConfirm")) }
                OutlinedButton(onClick = { action("REJECT_DESTINATION", null) }, enabled = enabled, modifier = Modifier.fillMaxWidth()) { Text(word("voiceChange")) }
            }
            if (conversation?.phase == "WAITING_FOR_LOCATION") Button(onClick = refresh, enabled = enabled && !state.locationBusy, modifier = Modifier.fillMaxWidth()) { Text(word("voiceRefreshLocation")) }
            if (conversation?.phase == "HANDOFF_READY") {
                Button(onClick = openUber, enabled = enabled && conversation.handoff != null, modifier = Modifier.fillMaxWidth()) { Text(word("voiceOpenUber")) }
                if (conversation.handoff == null) Text(word("voiceHandoffExpired"))
                Text(word("voiceUberNotice"), style = MaterialTheme.typography.bodyMedium)
            }
            (conversation?.candidates.orEmpty().flatMap { it.credits } + conversation?.selected?.credits.orEmpty())
                .distinct().forEach { Text(it, style = MaterialTheme.typography.labelSmall) }
            if (enabled && conversation?.phase != "AWAITING_DESTINATION") TextButton(onClick = { action("CANCEL_REQUEST", null) }) { Text(word("cancel")) }
        }
    }
}
