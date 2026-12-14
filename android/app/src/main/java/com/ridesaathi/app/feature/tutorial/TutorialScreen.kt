package com.ridesaathi.app.feature.tutorial

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.ridesaathi.app.AppSession
import com.ridesaathi.app.core.ui.components.IntroIllustration
import com.ridesaathi.app.core.ui.components.RideSecondaryButton
import com.ridesaathi.app.core.ui.components.LargeButton
import com.ridesaathi.app.core.ui.components.SectionCard

@Composable
internal fun TutorialScreen(
    step: Int,
    slides: List<TutorialController.TutorialSlide>,
    language: String,
    word: (String) -> String,
    onSpeak: (String) -> Unit,
    onPrevious: () -> Unit,
    onNext: () -> Unit
) {
    val slide = slides.getOrNull(step) ?: return
    val isLast = step == slides.lastIndex
    LaunchedEffect(step, language) {
        onSpeak("${word(slide.titleKey)}. ${word(slide.bodyKey)}")
    }
    Column(verticalArrangement = Arrangement.spacedBy(20.dp)) {
        LinearProgressIndicator(
            progress = { (step + 1).toFloat() / slides.size.toFloat() },
            modifier = Modifier.fillMaxWidth()
        )
        Text(
            word("tutorialTitle"),
            style = MaterialTheme.typography.headlineMedium
        )
        SectionCard {
            IntroIllustration()
            Text(
                word(slide.titleKey),
                style = MaterialTheme.typography.headlineMedium,
                textAlign = TextAlign.Center,
                modifier = Modifier.fillMaxWidth()
            )
            Text(
                word(slide.bodyKey),
                style = MaterialTheme.typography.bodyLarge,
                textAlign = TextAlign.Center,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.fillMaxWidth()
            )
        }
        RideSecondaryButton(
            label = word("replayAudio"),
            onClick = { onSpeak("${word(slide.titleKey)}. ${word(slide.bodyKey)}") },
            icon = "mic"
        )
        Row(
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            modifier = Modifier.fillMaxWidth()
        ) {
            if (step > 0) {
                RideSecondaryButton(
                    label = word("back"),
                    onClick = onPrevious,
                    modifier = Modifier.weight(1f)
                )
            }
            LargeButton(
                label = word(if (isLast) "startUsing" else "continue"),
                modifier = Modifier.weight(1f)
            ) {
                onNext()
            }
        }
    }
}

@Composable
internal fun AppSession.TutorialRoute() {
    TutorialScreen(
        tutorial.step,
        tutorial.slides,
        profile.language,
        ::word,
        { speak(it) },
        { tutorial.step-- },
        {
            if (tutorial.step == tutorial.slides.lastIndex) tutorial.finishTutorial()
            else tutorial.step++
        })
}
