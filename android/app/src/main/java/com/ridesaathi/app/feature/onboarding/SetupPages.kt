package com.ridesaathi.app.feature.onboarding

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.ridesaathi.app.core.ui.components.*
import com.ridesaathi.app.core.ui.theme.RideColors
import com.ridesaathi.app.domain.model.SavedPlace

/** Native controls stay scrollable with large type and above the keyboard. */
@Composable
internal fun SetupPage(
    title: String,
    hint: String,
    action: String,
    onNext: () -> Unit,
    enabled: Boolean = true,
    artwork: @Composable () -> Unit,
    content: @Composable ColumnScope.() -> Unit = {}
) {
    Column(Modifier.fillMaxSize().background(Brush.verticalGradient(listOf(RideColors.Sky, RideColors.Cream)))) {
        Column(
            Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(24.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(24.dp)
        ) {
            SetupHeading(title, hint)
            artwork()
            content()
        }
        RideActionFooter(action, onNext, enabled)
    }
}

@Composable
internal fun PermissionsScreen(
    locationGranted: Boolean, microphoneGranted: Boolean, busy: Boolean,
    word: (String) -> String, onLocation: () -> Unit, onMicrophone: () -> Unit, onNext: () -> Unit
) {
    BoxWithConstraints(Modifier.fillMaxSize()) {
    val showArtwork = maxHeight >= 760.dp && LocalDensity.current.fontScale <= 1.2f
    SetupPage(word("permissionsTitle"), word("permissionsHint"),
        word(if (locationGranted) "continue" else "allowLocation"), onNext, enabled = !busy,
        artwork = { if (showArtwork) HomeIllustration(Modifier.widthIn(max = 180.dp)) }) {
        PermissionCard("pin", word("locationPermissionTitle"), word("locationPermissionBody"),
            locationGranted, busy, word, onLocation)
        PermissionCard("mic", word("microphonePermissionTitle"), word("microphonePermissionBody"),
            microphoneGranted, busy, word, onMicrophone)
        Text(word("permissionsChoice"), style = MaterialTheme.typography.bodyMedium,
            textAlign = TextAlign.Center, color = RideColors.Slate)
    }
    }
}

@Composable
private fun PermissionCard(
    icon: String, title: String, body: String, granted: Boolean, busy: Boolean,
    word: (String) -> String, onRequest: () -> Unit
) {
    Surface(onClick = onRequest, enabled = !busy && !granted,
        shape = RoundedCornerShape(28.dp), color = MaterialTheme.colorScheme.surface,
        shadowElevation = 2.dp, modifier = Modifier.fillMaxWidth()) {
        Row(Modifier.padding(20.dp), horizontalArrangement = Arrangement.spacedBy(16.dp)) {
            Surface(shape = RoundedCornerShape(18.dp), color = if (icon == "mic") RideColors.Peach else RideColors.Mint) {
                Box(Modifier.size(44.dp), contentAlignment = Alignment.Center) {
                    RideIcon(icon, Modifier.size(28.dp), RideColors.Emerald)
                }
            }
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(title, style = MaterialTheme.typography.titleLarge, modifier = Modifier.semantics { heading() })
                Text(body, style = MaterialTheme.typography.bodyMedium, color = RideColors.Slate)
                Text(word(if (granted) "permissionAllowed" else "permissionAllow"),
                    style = MaterialTheme.typography.labelLarge, color = RideColors.Emerald)
            }
            if (granted) RideIcon("check", Modifier.size(20.dp), RideColors.Emerald)
        }
    }
}

@Composable
internal fun EverydayPlacesScreen(
    places: List<SavedPlace>, word: (String) -> String, onEdit: (SavedPlace) -> Unit,
    onAdd: (String) -> Unit, onNext: () -> Unit
) {
    SetupPage(word("onboardingPlacesTitle"), word("onboardingPlacesHint"), word("finishSetup"), onNext,
        artwork = { SavedPlacesIllustration(Modifier.widthIn(max = 320.dp)) }) {
        Surface(shape = RoundedCornerShape(24.dp), color = RideColors.Mint) {
            Text(word("placesOptional"), Modifier.padding(horizontal = 16.dp, vertical = 8.dp), color = RideColors.Emerald)
        }
        places.sortedByDescending { it.isHome }.forEach { place -> PlaceRow(place, word) { onEdit(place) } }
        if (places.none { !it.isHome }) {
            listOf("doctorPlace" to "pin", "familyPlace" to "home", "favoritePlace" to "pin").forEach { (key, icon) ->
                RidePlaceCard(word(key), icon, { onAdd(word(key)) })
            }
        } else RidePlaceCard(word("addPlace"), "plus", { onAdd("") })
        TextButton(onClick = onNext, modifier = Modifier.heightIn(min = 48.dp)) { Text(word("skipPlaces")) }
    }
}
