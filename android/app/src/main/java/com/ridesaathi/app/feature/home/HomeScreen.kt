package com.ridesaathi.app.feature.home

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ridesaathi.app.AppSession
import com.ridesaathi.app.R
import com.ridesaathi.app.core.ui.components.*
import com.ridesaathi.app.core.ui.theme.*
import com.ridesaathi.app.domain.model.Profile
import com.ridesaathi.app.domain.model.SavedPlace
import com.ridesaathi.app.navigation.openSettings

@Composable
internal fun HomeScreen(
    profile: Profile, places: List<SavedPlace>, voice: VoiceUiState,
    word: (String) -> String, onSelect: (SavedPlace) -> Unit,
    onMicrophone: () -> Unit, onPlaces: () -> Unit = {}
) {
    val sortedPlaces = remember(places) { places.sortedByDescending { it.isHome } }
    Box(Modifier.fillMaxSize()) {
        Image(painterResource(R.drawable.booking_street), null, Modifier.fillMaxSize(), contentScale = ContentScale.Crop)
        BoxWithConstraints(Modifier.fillMaxSize().safeDrawingPadding()) {
            val fontScale = LocalDensity.current.fontScale.coerceAtLeast(1f)
            val compact = maxHeight < 700.dp
            val heroHeight = (maxHeight - 170.dp * fontScale).coerceAtLeast((if (compact) 500.dp else 600.dp) * fontScale)
            Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()), horizontalAlignment = Alignment.CenterHorizontally) {
                Column(Modifier.widthIn(max = 620.dp).fillMaxWidth().then(if (voice.sessionActive) Modifier.heightIn(min = heroHeight) else Modifier.height(heroHeight)), horizontalAlignment = Alignment.CenterHorizontally) {
                    Row(Modifier.fillMaxWidth().padding(horizontal = 20.dp, vertical = if (compact) 8.dp else 12.dp), verticalAlignment = Alignment.CenterVertically) {
                        Box(Modifier.weight(1f)) { RideSaathiLogo() }
                        Surface(onClick = onPlaces, shape = CircleShape, color = Color(0xFFDCEAF5),
                            modifier = Modifier.size(48.dp).semantics { contentDescription = word("settings") }) {
                            Box(contentAlignment = Alignment.Center) {
                                if (profile.photoUrl.isNullOrBlank()) RideIcon("settings", Modifier.size(24.dp), RideColors.Navy)
                                else ProfilePhoto(profile.photoUrl, word("googleProfilePhoto"), Modifier.size(48.dp).clearAndSetSemantics {})
                            }
                        }
                    }
                    Spacer(Modifier.height(if (compact) 8.dp else 24.dp))
                    Text(word("bookingTitle"), Modifier.padding(horizontal = 36.dp).semantics { heading() },
                        style = MaterialTheme.typography.headlineLarge.copy(fontSize = if (compact) 30.sp else 34.sp, lineHeight = if (compact) 34.sp else 38.sp, fontWeight = FontWeight.Bold),
                        color = RideColors.Navy, textAlign = TextAlign.Center)
                    Spacer(Modifier.height(12.dp))
                    Text(word("bookingHint"), Modifier.padding(horizontal = 56.dp),
                        style = MaterialTheme.typography.titleMedium.copy(fontSize = if (compact) 16.sp else 18.sp, lineHeight = if (compact) 20.sp else 24.sp),
                        color = Color(0xFF7D87A2), textAlign = TextAlign.Center)
                    Spacer(if (voice.sessionActive) Modifier.height(16.dp) else Modifier.weight(1f))
                    BookingMicrophone(voice, word, onMicrophone, compact)
                    Surface(onClick = onMicrophone, shape = CircleShape, color = Color(0xFFF0FFF6)) {
                        Text(word(if (voice.connecting) "cancel" else if (voice.sessionActive) "voiceEnd" else "bookingTapSpeak"), Modifier.padding(horizontal = 22.dp, vertical = 10.dp),
                            style = MaterialTheme.typography.titleMedium, color = RideColors.Emerald)
                    }
                    if (voice.sessionActive) {
                        if (voice.connecting || voice.processing) LinearProgressIndicator(Modifier.width(160.dp).padding(top = 8.dp))
                        Text(word(voice.statusKey), Modifier.padding(12.dp), color = RideColors.Navy, textAlign = TextAlign.Center)
                        if (voice.assistantText.isNotBlank()) Text(voice.assistantText, Modifier.padding(horizontal = 24.dp), textAlign = TextAlign.Center, color = RideColors.Navy)
                        SpeechTranscript(voice.speechTranscript, voice.transcriptIsFinal, word)
                    }
                    Spacer(if (voice.sessionActive) Modifier.height(16.dp) else Modifier.weight(1f))
                }
                Surface(shape = RoundedCornerShape(topStart = 32.dp, topEnd = 32.dp), color = Color(0xFFFFFBF5), modifier = Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(top = 10.dp, bottom = 28.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Row(Modifier.fillMaxWidth().padding(horizontal = 24.dp), verticalAlignment = Alignment.CenterVertically) {
                            Text(word("places"), Modifier.weight(1f).semantics { heading() }, style = MaterialTheme.typography.titleLarge, color = RideColors.Navy)
                            TextButton(onClick = onPlaces) {
                                Text(word("seeAll"), color = Color(0xFF7D87A2))
                                RideIcon("arrow", Modifier.size(18.dp), Color(0xFF7D87A2))
                            }
                        }
                        if (sortedPlaces.isEmpty()) Box(Modifier.padding(horizontal = 24.dp)) {
                            RidePlaceCard(word("addPlace"), "plus", onPlaces)
                        } else LazyRow(contentPadding = PaddingValues(horizontal = 20.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            items(sortedPlaces, key = { it.id }) { place -> BookingPlaceCard(place, word) { onSelect(place) } }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun BookingMicrophone(voice: VoiceUiState, word: (String) -> String, onClick: () -> Unit, compact: Boolean) {
    val outerSize = if (compact) 160.dp else 190.dp
    Box(Modifier.size(outerSize), contentAlignment = Alignment.Center) {
        Box(Modifier.size(outerSize).clip(CircleShape).background(Color(0xFFDDF7E9).copy(alpha = .5f)))
        Box(Modifier.size(outerSize - 24.dp).clip(CircleShape).background(Color(0xFFD0F2E0).copy(alpha = .65f)))
        Surface(onClick = onClick, shape = CircleShape, color = Color.Transparent,
            modifier = Modifier.size(if (compact) 116.dp else 138.dp).semantics {
                contentDescription = word(if (voice.connecting) "cancel" else if (voice.sessionActive) "voiceEnd" else "bookingTapSpeak")
            }, shadowElevation = 3.dp) {
            Box(Modifier.fillMaxSize().background(Brush.linearGradient(listOf(Color(0xFF21BB8C), Color(0xFF00967E), Color(0xFF007563)))), contentAlignment = Alignment.Center) {
                RideIcon("mic", Modifier.size(64.dp), Color.White)
            }
        }
    }
}

@Composable
private fun BookingPlaceCard(place: SavedPlace, word: (String) -> String, onClick: () -> Unit) {
    val icon = when {
        place.isHome -> "home"
        place.name.contains("doctor", true) || place.name.contains("hospital", true) -> "medical"
        place.name.contains("family", true) -> "person"
        else -> placeIcon(place)
    }
    val tint = when (icon) { "home" -> RideColors.Emerald; "medical" -> Color(0xFFFF5539); else -> Color(0xFF6651EC) }
    Surface(onClick = onClick, shape = RoundedCornerShape(22.dp), color = Color.White, modifier = Modifier.width(166.dp)) {
        Row(Modifier.padding(12.dp).heightIn(min = 54.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Box(Modifier.size(40.dp).clip(CircleShape).background(tint.copy(alpha = .1f)), contentAlignment = Alignment.Center) {
                RideIcon(if (icon == "medical") "plus" else icon, Modifier.size(24.dp), tint)
            }
            Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                Text(if (place.isHome) word("home") else place.name, style = MaterialTheme.typography.titleSmall, color = RideColors.Navy, maxLines = 2, overflow = TextOverflow.Ellipsis)
                Text(place.address.substringBefore(','), style = MaterialTheme.typography.bodySmall, color = Color(0xFF7D87A2), maxLines = 2, overflow = TextOverflow.Ellipsis)
            }
        }
    }
}

@Composable
internal fun AppSession.HomeRoute() {
    HomeScreen(profile, places, voice.state, ::word, { ride.choose(it) }, voice::toggleListening, ::openSettings)
}
