package com.ridesaathi.app.feature.onboarding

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

/** Explains the Uber handoff. The phone screen is an illustrative example, not a live fare quote. */
@Composable
internal fun UberFinishSlide(page: Int, pageCount: Int, word: (String) -> String, onSpeak: (String) -> Unit, onNext: () -> Unit) {
    val title = word("tutorialUberTitle")
    val body = word("tutorialUberBody")
    val replay = { onSpeak("$title. $body") }
    BoxWithConstraints(Modifier.fillMaxSize()) {
        val width = maxWidth
        val density = LocalDensity.current
        val measurer = rememberTextMeasurer()
        val textConstraints = Constraints(maxWidth = with(density) { (width - 40.dp).roundToPx().coerceAtLeast(1) })
        val titleHeight = measurer.measure(title, MaterialTheme.typography.headlineLarge.copy(fontSize = 32.sp, lineHeight = 35.sp), constraints = textConstraints).size.height
        val bodyHeight = measurer.measure(body, MaterialTheme.typography.bodyLarge.copy(fontSize = 16.sp, lineHeight = 22.sp), constraints = textConstraints).size.height
        val headingHeight = with(density) { (titleHeight + bodyHeight).toDp() } + 8.dp
        val insets = WindowInsets.safeDrawing
        val safeHeight = maxHeight - with(density) { (insets.getTop(this) + insets.getBottom(this)).toDp() }
        val reflow = density.fontScale > 1.2f || safeHeight < 650.dp || headingHeight > safeHeight * .18f
        if (reflow) {
            Column(Modifier.fillMaxSize().safeDrawingPadding().verticalScroll(rememberScrollState()), horizontalAlignment = Alignment.CenterHorizontally) {
                RideSaathiLogo(Modifier.padding(24.dp))
                SetupHeading(title, body, Modifier.padding(horizontal = 20.dp), titleSize = 32, bodySize = 16)
                Image(painterResource(R.drawable.uber_scene), null,
                    Modifier.padding(top = 16.dp).fillMaxWidth().height(width * 1.05f)
                        .semantics { contentDescription = word("replayAudio") }
                        .clickable(onClickLabel = word("replayAudio"), onClick = replay),
                    contentScale = ContentScale.Crop)
                DestinationLabel(word("uberDestinationFilled"), Modifier.padding(16.dp))
                UberFinishActions(page, pageCount, word, onNext, Modifier.padding(top = 8.dp, bottom = 24.dp))
            }
        } else {
            Image(painterResource(R.drawable.uber_scene), null, Modifier.matchParentSize(), contentScale = ContentScale.Crop)
            BoxWithConstraints(Modifier.fillMaxSize().safeDrawingPadding()) {
                val height = maxHeight
                val contentWidth = maxWidth
                RideSaathiLogo(Modifier.align(Alignment.TopCenter).padding(top = height * .075f))
                SetupHeading(title, body, Modifier.padding(top = height * .15f, start = 20.dp, end = 20.dp), titleSize = 32, bodySize = 16)
                Box(Modifier.fillMaxWidth().height(height * .46f).offset(y = height * .33f)
                    .semantics { contentDescription = word("replayAudio") }
                    .clickable(onClickLabel = word("replayAudio"), onClick = replay))
                DestinationLabel(word("uberDestinationFilled"), Modifier.offset(x = contentWidth * .615f, y = height * .365f).width(contentWidth * .255f))
                UberFinishActions(page, pageCount, word, onNext, Modifier.align(Alignment.BottomCenter).padding(bottom = height * .06f))
            }
        }
    }
}

@Composable
private fun DestinationLabel(label: String, modifier: Modifier) {
    Surface(modifier, shape = RoundedCornerShape(topStart = 24.dp, topEnd = 24.dp, bottomEnd = 24.dp, bottomStart = 4.dp), color = Color.White) {
        Text(label, Modifier.padding(horizontal = 10.dp, vertical = 12.dp), fontSize = 12.sp, lineHeight = 15.sp,
            fontWeight = FontWeight.Medium, textAlign = TextAlign.Center, color = RideColors.Navy)
    }
}

@Composable
private fun UberFinishActions(page: Int, count: Int, word: (String) -> String, onNext: () -> Unit, modifier: Modifier) {
    Column(modifier.fillMaxWidth().padding(horizontal = 18.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Row(Modifier.semantics { progressBarRangeInfo = ProgressBarRangeInfo(page.toFloat(), 0f..(count - 1).toFloat()) }, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            repeat(count) { index -> Box(Modifier.size(10.dp).clip(CircleShape).background(if (index == page) RideColors.Emerald else Color(0xFFD6D6CC))) }
        }
        Spacer(Modifier.height(18.dp))
        LargeButton(word("continue"), onClick = onNext)
    }
}
