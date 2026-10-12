package com.ridesaathi.app.feature.onboarding

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.ProgressBarRangeInfo
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.progressBarRangeInfo
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.text.rememberTextMeasurer
import com.ridesaathi.app.R
import com.ridesaathi.app.core.ui.components.IntroIllustration
import com.ridesaathi.app.core.ui.components.LargeButton
import com.ridesaathi.app.core.ui.components.RideSaathiLogo
import com.ridesaathi.app.core.ui.theme.RideColors

/** The first slide owns its background and safe insets, including the illustrated header. */
@Composable
internal fun OpeningSlide(
    title: String,
    body: String,
    pageCount: Int,
    word: (String) -> String,
    onReplay: () -> Unit,
    onNext: () -> Unit
) {
    BoxWithConstraints(Modifier.fillMaxSize()) {
        val density = LocalDensity.current
        val textMeasurer = rememberTextMeasurer()
        val textConstraints = Constraints(maxWidth = with(density) { (maxWidth - 48.dp).roundToPx().coerceAtLeast(1) })
        val titleHeight = textMeasurer.measure(title, MaterialTheme.typography.headlineLarge.copy(fontSize = 34.sp, lineHeight = 37.sp), constraints = textConstraints).size.height
        val bodyHeight = textMeasurer.measure(body, MaterialTheme.typography.bodyLarge.copy(fontSize = 19.sp, lineHeight = 25.sp), constraints = textConstraints).size.height
        val headingHeight = with(density) { (titleHeight + bodyHeight).toDp() } + 8.dp
        val accessibleLayout = density.fontScale > 1.2f || maxHeight < maxWidth * 1.4f || headingHeight > maxHeight * .22f
        if (accessibleLayout) {
            // Text reflows in document order instead of overlapping the illustrated subject.
            Column(
                Modifier.fillMaxSize().safeDrawingPadding().verticalScroll(rememberScrollState()),
                horizontalAlignment = Alignment.CenterHorizontally
            ) {
                RideSaathiLogo(Modifier.padding(top = 24.dp, bottom = 32.dp, start = 24.dp, end = 24.dp))
                SetupHeading(title, body, Modifier.padding(horizontal = 24.dp), titleSize = 32, bodySize = 18)
                IntroIllustration(Modifier.padding(top = 20.dp).clickable(onClickLabel = word("replayAudio"), onClick = onReplay))
                OpeningActions(pageCount, word, onNext, Modifier.padding(vertical = 24.dp), wideButton = true)
            }
        } else {
            Image(
                painterResource(R.drawable.opening_scene), contentDescription = null,
                modifier = Modifier.matchParentSize(), contentScale = ContentScale.Crop
            )
            BoxWithConstraints(Modifier.fillMaxSize().safeDrawingPadding()) {
                val sceneHeight = maxHeight
                RideSaathiLogo(
                    Modifier.align(Alignment.TopCenter).padding(top = sceneHeight * .085f)
                )
                SetupHeading(
                    title, body,
                    Modifier.padding(top = sceneHeight * .20f, start = 24.dp, end = 24.dp),
                    titleSize = 34, bodySize = 19
                )
                // Keep the illustration's replay-audio affordance away from the text and CTA.
                Box(Modifier.align(Alignment.Center).fillMaxWidth().height(sceneHeight * .35f)
                    .offset(y = sceneHeight * .12f)
                    .semantics { contentDescription = word("replayAudio") }
                    .clickable(onClickLabel = word("replayAudio"), onClick = onReplay))
                OpeningActions(
                    pageCount, word, onNext,
                    Modifier.align(Alignment.BottomCenter).padding(bottom = sceneHeight * .07f)
                )
            }
        }
    }
}

@Composable
private fun OpeningActions(pageCount: Int, word: (String) -> String, onNext: () -> Unit, modifier: Modifier = Modifier, wideButton: Boolean = false) {
    Column(modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally) {
        Row(
            Modifier.semantics { progressBarRangeInfo = ProgressBarRangeInfo(0f, 0f..(pageCount - 1).coerceAtLeast(1).toFloat()) },
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            repeat(pageCount) { index ->
                Box(Modifier.size(9.dp).clip(CircleShape)
                    .background(if (index == 0) RideColors.Emerald else Color(0xFFD6D6CC)))
            }
        }
        Spacer(Modifier.height(18.dp))
        LargeButton(word("getStarted"), modifier = Modifier.fillMaxWidth(if (wideButton) .88f else .63f), onClick = onNext)
    }
}
