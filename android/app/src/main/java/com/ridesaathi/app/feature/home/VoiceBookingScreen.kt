package com.ridesaathi.app.feature.home

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.ridesaathi.app.AppSession
import com.ridesaathi.app.core.ui.components.RideIcon
import com.ridesaathi.app.core.ui.theme.RideColors
import com.ridesaathi.app.data.voice.VoicePlace

/** Choices and destination confirmation; connecting and listening remain on Home. */
@Composable
internal fun VoiceBookingScreen(state: VoiceUiState, word: (String) -> String,
    action: (String, String?) -> Unit, refresh: () -> Unit, openUber: () -> Unit, end: () -> Unit) {
    val stage = state.stage
    val conversation = if (state.processing || state.actionBusy) state.displayedConversation
        else state.conversation ?: state.displayedConversation
    val enabled = state.sessionActive && !state.processing && !state.actionBusy && state.conversation?.processing == false
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
        Column(Modifier.widthIn(max = 600.dp).fillMaxSize()) {
            // Reset scrolling on phase changes so confirmation never opens halfway down a list.
            key(stage) {
                Column(Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState()).padding(24.dp),
                    verticalArrangement = Arrangement.spacedBy(20.dp)) {
                    Text(word("voiceBooking"), style = MaterialTheme.typography.labelLarge, color = RideColors.Emerald)
                    Text(word(stage.titleKey), style = MaterialTheme.typography.headlineMedium,
                        modifier = Modifier.semantics { heading(); liveRegion = LiveRegionMode.Polite })
                    when (stage) {
                        VoiceBookingStage.Booking -> Unit // Rendered by HomeRoute during startup/listening.
                        VoiceBookingStage.Selection -> {
                            Text(word("voiceChooseHint"), style = MaterialTheme.typography.bodyLarge, color = RideColors.Slate)
                            conversation?.candidates?.forEachIndexed { index, place ->
                                key(place.ref) {
                                    VoicePlaceCard(place, word, index + 1, enabled) { action("SELECT_CANDIDATE", place.ref) }
                                }
                            }
                        }
                        VoiceBookingStage.Confirmation -> {
                            Text(word(when (conversation?.phase) {
                                "WAITING_FOR_LOCATION" -> "voicePickupHint"
                                "HANDOFF_READY" -> "voiceUberNotice"
                                else -> "voiceConfirmHint"
                            }), style = MaterialTheme.typography.bodyLarge, color = RideColors.Slate)
                            conversation?.selected?.let { VoicePlaceCard(it, word) }
                        }

                    }
                    if (state.processing || state.actionBusy || state.locationBusy) LinearProgressIndicator(Modifier.fillMaxWidth())
                    (conversation?.candidates.orEmpty().flatMap { it.credits } + conversation?.selected?.credits.orEmpty())
                        .distinct().forEach { Text(it, style = MaterialTheme.typography.labelSmall, color = RideColors.Slate) }
                }
            }
            Surface(shadowElevation = 4.dp) {
                Column(Modifier.fillMaxWidth().padding(horizontal = 24.dp, vertical = 12.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    when (stage) {
                        VoiceBookingStage.Confirmation -> when (conversation?.phase) {
                            "WAITING_FOR_LOCATION" -> Button(onClick = refresh, enabled = enabled && !state.locationBusy,
                                modifier = Modifier.fillMaxWidth()) { Text(word("voiceRefreshLocation")) }
                            "HANDOFF_READY" -> Button(onClick = openUber, enabled = enabled && conversation.handoff != null,
                                modifier = Modifier.fillMaxWidth()) { Text(word("voiceOpenUber")) }
                            else -> {
                            Button(onClick = { action("CONFIRM_DESTINATION", null) }, enabled = enabled,
                                modifier = Modifier.fillMaxWidth(), shape = RoundedCornerShape(16.dp), contentPadding = PaddingValues(16.dp)) {
                                Text(word("voiceConfirm"))
                            }
                            TextButton(onClick = { action("REJECT_DESTINATION", null) }, enabled = enabled,
                                modifier = Modifier.fillMaxWidth()) { Text(word("voiceChange")) }
                        }
                        }
                        VoiceBookingStage.Selection -> TextButton(onClick = { action("CANCEL_REQUEST", null) },
                            enabled = enabled, modifier = Modifier.fillMaxWidth()) { Text(word("voiceChange")) }
                        else -> Unit
                    }
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                        Text(word(state.statusKey), Modifier.weight(1f), style = MaterialTheme.typography.labelMedium,
                            color = RideColors.Slate)
                        TextButton(onClick = end, modifier = Modifier.weight(1.4f)) { Text(word("voiceEnd")) }
                    }
                }
            }
        }
    }
}

@Composable
private fun VoicePlaceCard(place: VoicePlace, word: (String) -> String, number: Int? = null,
    enabled: Boolean = true, choose: (() -> Unit)? = null) {
    var expanded by remember(place.ref) { mutableStateOf(false) }
    val content: @Composable () -> Unit = {
        Column(Modifier.fillMaxWidth().padding(18.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.Top) {
                if (number != null) Text(number.toString(), style = MaterialTheme.typography.titleMedium, color = RideColors.Emerald)
                else RideIcon("pin", Modifier.size(24.dp), RideColors.Emerald)
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text(place.name, style = MaterialTheme.typography.titleMedium, color = RideColors.Navy)
                    Text(place.address, style = MaterialTheme.typography.bodyMedium, color = RideColors.Slate,
                        maxLines = if (expanded) Int.MAX_VALUE else 3, overflow = TextOverflow.Ellipsis)
                    TextButton(onClick = { expanded = !expanded }, contentPadding = PaddingValues(0.dp)) {
                        Text(word(if (expanded) "voiceHideAddress" else "voiceShowAddress"))
                    }
                }
                if (choose != null) RideIcon("arrow", Modifier.size(20.dp), RideColors.Emerald)
            }
        }
    }
    if (choose == null) Surface(shape = RoundedCornerShape(20.dp), border = BorderStroke(1.dp, RideColors.Border), content = content)
    else Surface(onClick = choose, enabled = enabled, shape = RoundedCornerShape(20.dp),
        border = BorderStroke(1.dp, RideColors.Border), content = content)
}

@Composable
internal fun AppSession.VoiceBookingRoute() = VoiceBookingScreen(
    voice.state, ::word, voice::action, voice::refreshLocation, voice::openUber, voice::endSession)
