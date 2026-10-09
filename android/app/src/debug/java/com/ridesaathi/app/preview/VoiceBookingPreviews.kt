package com.ridesaathi.app.preview

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import com.ridesaathi.app.core.ui.components.RideScreenHeader
import com.ridesaathi.app.core.ui.theme.RideTheme
import com.ridesaathi.app.data.voice.VoiceConversation
import com.ridesaathi.app.data.voice.VoicePlace
import com.ridesaathi.app.feature.home.VoiceBookingScreen
import com.ridesaathi.app.feature.home.HomeScreen
import com.ridesaathi.app.feature.home.VoiceBookingStage
import com.ridesaathi.app.domain.model.Profile
import com.ridesaathi.app.feature.home.VoiceUiState
import com.ridesaathi.app.localization.Words
import org.json.JSONObject

@Composable
internal fun VoiceBookingPreview(phase: String = "AWAITING_SELECTION", language: String = "en") {
    val places = listOf(
        VoicePlace("area", "Ameerpet", "Ameerpet, Hyderabad, Telangana, India", emptyList()),
        VoicePlace("metro", "Ameerpet Metro Station", "Ameerpet Metro Station, Aditya Enclave, Ameerpet Road - Panjagutta Main Road, Yellareddyguda, Ward 97 Somajiguda, Greater Hyderabad Municipal Corporation Central Zone, Hyderabad, Ameerpet Mandal, Hyderabad, Telangana, 500073, India", emptyList()),
        VoicePlace("pillar", "Ameerpet Metro Station Pillar No.1063", "Ameerpet Metro Station Pillar No.1063, Sai Sarathi Nagar, Ameerpet, Hyderabad, Telangana 500073, Ameerpet, Hyderabad, Telangana", emptyList())
    )
    val state = VoiceUiState().apply {
        sessionActive = true
        connecting = phase == "CONNECTING"
        listening = !connecting
        statusKey = if (connecting) "voiceConnecting" else "listening"
        conversation = VoiceConversation(1, 1, phase, false, places,
            if (phase in listOf("AWAITING_CONFIRMATION", "WAITING_FOR_LOCATION", "HANDOFF_READY")) places[1] else null,
            if (phase == "HANDOFF_READY") JSONObject() else null)
    }
    val word: (String) -> String = { Words.get(language, it) }
    RideTheme {
        Surface(color = MaterialTheme.colorScheme.background) {
            Column(Modifier.fillMaxSize()) {
                if (state.stage != VoiceBookingStage.Booking) RideScreenHeader(onBack = {}, backLabel = word("back"), showBrand = false)
                if (state.stage == VoiceBookingStage.Booking) HomeScreen(Profile(), emptyList(), state, word, {}, {})
                else VoiceBookingScreen(state, word, { _, _ -> }, {}, {}, {})
            }
        }
    }
}
