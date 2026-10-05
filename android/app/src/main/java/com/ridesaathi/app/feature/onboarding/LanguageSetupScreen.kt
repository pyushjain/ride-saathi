package com.ridesaathi.app.feature.onboarding

import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ridesaathi.app.R
import com.ridesaathi.app.core.ui.components.LargeButton
import com.ridesaathi.app.core.ui.components.RideLanguageChoices
import com.ridesaathi.app.core.ui.theme.RideColors

/** Full-bleed illustrated first step. The shell supplies the brand and system insets. */
@Composable
internal fun LanguageSetupScreen(
    language: String,
    word: (String) -> String,
    onSelect: (String) -> Unit,
    onNext: () -> Unit
) {
    BoxWithConstraints(Modifier.fillMaxSize()) {
        // Grow the scene on taller phones without stretching the artwork. Keep all controls
        // reachable by scrolling when translated text or accessibility fonts need more room.
        val sceneHeight = (maxHeight - 385.dp).coerceIn(maxWidth * .47f, maxWidth * .8f)
        Column(
            Modifier.fillMaxSize().verticalScroll(rememberScrollState()),
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            Image(
                painterResource(R.drawable.language_art), contentDescription = null,
                modifier = Modifier.fillMaxWidth().height(sceneHeight),
                contentScale = ContentScale.Crop,
                alignment = Alignment.BottomCenter
            )
            Column(
                Modifier.fillMaxWidth().padding(horizontal = 18.dp),
                horizontalAlignment = Alignment.CenterHorizontally
            ) {
                Text(
                    word("language"),
                    style = MaterialTheme.typography.headlineLarge.copy(fontSize = 29.sp, lineHeight = 34.sp),
                    textAlign = TextAlign.Center,
                    modifier = Modifier.fillMaxWidth().semantics { heading() }
                )
                Spacer(Modifier.height(6.dp))
                Text(
                    word("onboardingLanguageHint"),
                    style = MaterialTheme.typography.bodyLarge.copy(fontSize = 16.sp, lineHeight = 20.sp),
                    color = RideColors.Slate, textAlign = TextAlign.Center,
                    modifier = Modifier.fillMaxWidth().padding(horizontal = 28.dp)
                )
                Spacer(Modifier.height(15.dp))
                RideLanguageChoices(language, onSelect, illustrated = true)
                Spacer(Modifier.height(14.dp))
                LargeButton(word("continue"), onClick = onNext, modifier = Modifier.padding(horizontal = 3.dp))
                Spacer(Modifier.height(16.dp))
            }
        }
    }
}
