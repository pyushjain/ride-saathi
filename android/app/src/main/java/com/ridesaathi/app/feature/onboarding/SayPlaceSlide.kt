package com.ridesaathi.app.feature.onboarding

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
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
import com.ridesaathi.app.core.ui.components.*
import com.ridesaathi.app.core.ui.theme.RideColors

/** A narrated example, not a live destination search or a microphone permission request. */
@Composable
internal fun SayPlaceSlide(page: Int, pageCount: Int, word: (String) -> String, onSpeak: (String) -> Unit, onNext: () -> Unit) {
    val title = word("tutorialSpeakTitle")
    val body = word("tutorialSpeakBody")
    val replay = { onSpeak("$title. $body") }
    BoxWithConstraints(Modifier.fillMaxSize()) {
        val width = maxWidth
        val density = LocalDensity.current
        val measurer = rememberTextMeasurer()
        val constraints = Constraints(maxWidth = with(density) { (width - 40.dp).roundToPx().coerceAtLeast(1) })
        val headingPixels = measurer.measure(title, MaterialTheme.typography.headlineLarge.copy(fontSize = 36.sp, lineHeight = 39.sp), constraints = constraints).size.height +
            measurer.measure(body, MaterialTheme.typography.bodyLarge.copy(fontSize = 17.sp, lineHeight = 23.sp), constraints = constraints).size.height
        val headingHeight = with(density) { headingPixels.toDp() } + 8.dp
        val insets = WindowInsets.safeDrawing
        val safeHeight = maxHeight - with(density) { (insets.getTop(this) + insets.getBottom(this)).toDp() }
        val reflow = density.fontScale > 1.2f || safeHeight < 660.dp || headingHeight > safeHeight * .235f
        if (reflow) {
            Column(Modifier.fillMaxSize().safeDrawingPadding().verticalScroll(rememberScrollState()), horizontalAlignment = Alignment.CenterHorizontally) {
                RideSaathiLogo(Modifier.padding(24.dp))
                SetupHeading(title, body, Modifier.padding(horizontal = 20.dp), titleSize = 32, bodySize = 17)
                Image(painterResource(R.drawable.say_place_scene), null, Modifier.padding(top = 16.dp).fillMaxWidth().height(width * .7f), contentScale = ContentScale.Crop)
                Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Text(word("sayExampleQuote"), Modifier.weight(1f), style = MaterialTheme.typography.titleLarge, textAlign = TextAlign.Center)
                    ExampleMicrophone(word("replayAudio"), replay, Modifier.size(84.dp))
                }
                ExamplePlaces(word, onSpeak, Modifier.padding(horizontal = 20.dp), largeText = true)
                SayPlaceActions(page, pageCount, word, onNext, Modifier.padding(top = 24.dp, bottom = 24.dp))
            }
        } else {
            Image(painterResource(R.drawable.say_place_scene), null, Modifier.matchParentSize(), contentScale = ContentScale.Crop)
            BoxWithConstraints(Modifier.fillMaxSize().safeDrawingPadding()) {
                val height = maxHeight
                val contentWidth = maxWidth
                RideSaathiLogo(Modifier.align(Alignment.TopCenter).padding(top = height * .07f))
                SetupHeading(title, body, Modifier.padding(top = height * .15f, start = 20.dp, end = 20.dp), titleSize = 36, bodySize = 17)
                Surface(
                    modifier = Modifier.offset(x = contentWidth * .27f, y = height * .375f).width(contentWidth * .27f),
                    shape = RoundedCornerShape(topStart = 24.dp, topEnd = 24.dp, bottomEnd = 24.dp, bottomStart = 4.dp), color = Color.White
                ) {
                    Text(word("sayExampleQuote"), Modifier.padding(horizontal = 9.dp, vertical = 10.dp), fontSize = 14.sp, lineHeight = 16.sp, fontWeight = FontWeight.Bold, textAlign = TextAlign.Center)
                }
                ExampleMicrophone(word("replayAudio"), replay, Modifier.offset(x = contentWidth * .56f, y = height * .375f).size(contentWidth * .25f))
                ExamplePlaces(word, onSpeak, Modifier.offset(x = contentWidth * .56f, y = height * .515f).width(contentWidth * .415f))
                SayPlaceActions(page, pageCount, word, onNext, Modifier.align(Alignment.BottomCenter).padding(bottom = height * .05f))
            }
        }
    }
}

@Composable
private fun ExampleMicrophone(label: String, onReplay: () -> Unit, modifier: Modifier) {
    Box(modifier.clip(CircleShape).background(Color(0xFFDDF7EC)).border(1.dp, Color(0xFFB4EAD6), CircleShape)
        .semantics { contentDescription = label }.clickable(onClickLabel = label, onClick = onReplay), contentAlignment = Alignment.Center) {
        Box(Modifier.fillMaxSize(.8f).clip(CircleShape).background(Color(0xFFC1F0DF)), contentAlignment = Alignment.Center) {
            Box(Modifier.fillMaxSize(.82f).clip(CircleShape).background(Color.White), contentAlignment = Alignment.Center) {
                RideIcon("mic", Modifier.fillMaxSize(.6f), RideColors.Emerald)
            }
        }
    }
}

@Composable
private fun ExamplePlaces(word: (String) -> String, onSpeak: (String) -> Unit, modifier: Modifier, largeText: Boolean = false) {
    val examples = listOf(
        Triple("sayExampleDoctor", "sayExampleHospital", "hospital"),
        Triple("home", "sayExampleHomeArea", "home"),
        Triple("sayExampleTemple", "sayExampleTempleName", "temple")
    )
    Column(modifier, verticalArrangement = Arrangement.spacedBy(6.dp)) {
        examples.forEach { (label, detail, icon) ->
            Surface(shape = RoundedCornerShape(13.dp), color = Color(0xFFFFFDFC), modifier = Modifier.fillMaxWidth()) {
                Row(Modifier.fillMaxWidth().heightIn(min = 48.dp)
                    .clickable(onClickLabel = word("replayAudio")) { onSpeak("${word(label)}. ${word(detail)}") }
                    .padding(horizontal = 8.dp, vertical = 7.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(7.dp)) {
                    if (icon == "hospital") {
                        Box(Modifier.size(30.dp).clip(RoundedCornerShape(9.dp)).background(Color(0xFFFFE7E5)), contentAlignment = Alignment.Center) {
                            RideIcon("plus", Modifier.size(23.dp), Color(0xFFEC3937))
                        }
                    } else RideIconBadge(icon, home = icon == "home", size = 30.dp)
                    Column(Modifier.weight(1f)) {
                        Text(word(label), fontSize = if (largeText) 16.sp else 13.sp, lineHeight = if (largeText) 21.sp else 16.sp, fontWeight = FontWeight.Bold)
                        Text(word(detail), fontSize = if (largeText) 13.sp else 10.sp, lineHeight = if (largeText) 18.sp else 13.sp, color = RideColors.Slate)
                    }
                    RideIcon("forward", Modifier.size(13.dp), RideColors.Slate)
                }
            }
        }
    }
}

@Composable
private fun SayPlaceActions(page: Int, count: Int, word: (String) -> String, onNext: () -> Unit, modifier: Modifier) {
    Column(modifier.fillMaxWidth().padding(horizontal = 16.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Row(Modifier.semantics { progressBarRangeInfo = ProgressBarRangeInfo(page.toFloat(), 0f..(count - 1).toFloat()) }, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            repeat(count) { index -> Box(Modifier.size(10.dp).clip(CircleShape).background(if (index == page) RideColors.Emerald else Color(0xFFD6D6CC))) }
        }
        Spacer(Modifier.height(14.dp))
        LargeButton(word("continue"), onClick = onNext)
    }
}
