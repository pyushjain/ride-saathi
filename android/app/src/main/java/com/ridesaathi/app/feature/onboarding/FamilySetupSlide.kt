package com.ridesaathi.app.feature.onboarding

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ridesaathi.app.R
import com.ridesaathi.app.core.ui.components.LargeButton
import com.ridesaathi.app.core.ui.components.RideSaathiLogo
import com.ridesaathi.app.core.ui.theme.RideColors

/** Second onboarding slide: explanatory cards, with setup deferred to the later steps. */
@Composable
internal fun FamilySetupSlide(pageCount: Int, word: (String) -> String, onReplay: () -> Unit, onNext: () -> Unit) {
    BoxWithConstraints(Modifier.fillMaxSize()) {
        val sceneWidth = maxWidth
        val density = LocalDensity.current
        val measurer = rememberTextMeasurer()
        val title = word("introFamilyTitle")
        val body = word("introFamilyBody")
        val textConstraints = Constraints(maxWidth = with(density) { (maxWidth - 48.dp).roundToPx().coerceAtLeast(1) })
        val titleHeight = measurer.measure(title, MaterialTheme.typography.headlineLarge.copy(fontSize = 32.sp, lineHeight = 35.sp), constraints = textConstraints).size.height
        val bodyHeight = measurer.measure(body, MaterialTheme.typography.bodyLarge.copy(fontSize = 16.sp, lineHeight = 22.sp), constraints = textConstraints).size.height
        val insets = WindowInsets.safeDrawing
        val availableHeight = maxHeight - with(density) { (insets.getTop(this) + insets.getBottom(this)).toDp() }
        val headingHeight = with(density) { (titleHeight + bodyHeight).toDp() } + 8.dp
        val reflow = density.fontScale > 1.2f || availableHeight < 650.dp || headingHeight > availableHeight * .21f
        if (reflow) {
            Column(
                Modifier.fillMaxSize().safeDrawingPadding().verticalScroll(rememberScrollState()),
                horizontalAlignment = Alignment.CenterHorizontally
            ) {
                RideSaathiLogo(Modifier.padding(horizontal = 24.dp, vertical = 24.dp))
                SetupHeading(title, body, Modifier.padding(horizontal = 24.dp), titleSize = 32, bodySize = 16)
                Image(
                    painterResource(R.drawable.family_scene), null,
                    Modifier.padding(top = 16.dp).fillMaxWidth().height(sceneWidth * .56f)
                        .semantics { contentDescription = word("replayAudio") }
                        .clickable(onClickLabel = word("replayAudio"), onClick = onReplay),
                    contentScale = ContentScale.Crop
                )
                FamilyActions(pageCount, word, onNext, Modifier.padding(top = 16.dp, bottom = 24.dp), stacked = true)
            }
        } else {
            Image(painterResource(R.drawable.family_scene), null, Modifier.matchParentSize(), contentScale = ContentScale.Crop)
            BoxWithConstraints(Modifier.fillMaxSize().safeDrawingPadding()) {
                val height = maxHeight
                RideSaathiLogo(Modifier.align(Alignment.TopCenter).padding(top = height * .075f))
                SetupHeading(title, body, Modifier.padding(top = height * .15f, start = 24.dp, end = 24.dp), titleSize = 32, bodySize = 16)
                Box(Modifier.fillMaxWidth().height(height * .25f).offset(y = height * .36f)
                    .semantics { contentDescription = word("replayAudio") }
                    .clickable(onClickLabel = word("replayAudio"), onClick = onReplay))
                FamilyActions(pageCount, word, onNext, Modifier.align(Alignment.BottomCenter).padding(bottom = height * .05f))
            }
        }
    }
}

@Composable
private fun FamilyActions(pageCount: Int, word: (String) -> String, onNext: () -> Unit, modifier: Modifier = Modifier, stacked: Boolean = false) {
    val features = listOf(
        Triple(R.drawable.family_home, "home", "introHomeDetail"),
        Triple(R.drawable.family_work, "introWorkLabel", "introWorkDetail"),
        Triple(R.drawable.place_regular, "introRegularLabel", "introRegularDetail")
    )
    Column(modifier.fillMaxWidth().padding(horizontal = 16.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        if (stacked) {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                features.forEach { (image, label, detail) -> FamilyFeature(image, word(label), word(detail), Modifier.fillMaxWidth(), horizontal = true) }
            }
        } else {
            Row(Modifier.fillMaxWidth().height(IntrinsicSize.Max), horizontalArrangement = Arrangement.spacedBy(9.dp)) {
                features.forEach { (image, label, detail) -> FamilyFeature(image, word(label), word(detail), Modifier.weight(1f).fillMaxHeight()) }
            }
        }
        Spacer(Modifier.height(18.dp))
        Row(
            Modifier.semantics { progressBarRangeInfo = ProgressBarRangeInfo(1f, 0f..(pageCount - 1).coerceAtLeast(1).toFloat()) },
            horizontalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            repeat(pageCount) { index ->
                Box(Modifier.size(10.dp).clip(CircleShape).background(if (index == 1) RideColors.Emerald else Color(0xFFD6D6CC)))
            }
        }
        Spacer(Modifier.height(20.dp))
        LargeButton(word("continue"), modifier = Modifier.padding(horizontal = 2.dp), onClick = onNext)
    }
}

@Composable
private fun FamilyFeature(image: Int, label: String, detail: String, modifier: Modifier, horizontal: Boolean = false) {
    Surface(modifier.semantics(mergeDescendants = true) {}, shape = RoundedCornerShape(17.dp), color = Color(0xFFFFFDFC), border = BorderStroke(1.dp, RideColors.Border)) {
        if (horizontal) {
            Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                Image(painterResource(image), null, Modifier.size(62.dp))
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text(label, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                    Text(detail.replace('\n', ' '), style = MaterialTheme.typography.bodyMedium, color = RideColors.Slate)
                }
            }
        } else {
            Column(Modifier.padding(horizontal = 5.dp, vertical = 9.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                Image(painterResource(image), null, Modifier.size(62.dp))
                Spacer(Modifier.height(3.dp))
                Text(label, fontSize = 13.sp, lineHeight = 16.sp, fontWeight = FontWeight.Bold, textAlign = TextAlign.Center)
                Spacer(Modifier.height(4.dp))
                Text(detail, fontSize = 11.sp, lineHeight = 14.sp, color = RideColors.Slate, textAlign = TextAlign.Center)
            }
        }
    }
}
