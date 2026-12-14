package com.ridesaathi.app.feature.tutorial

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.setValue
import com.ridesaathi.app.AppSession
import com.ridesaathi.app.navigation.AppScreen

internal class TutorialController(private val app: AppSession) {
    var step by mutableIntStateOf(0)

    data class TutorialSlide(val titleKey: String, val bodyKey: String)

    val slides = listOf(
        TutorialSlide("tutorialSpeakTitle", "tutorialSpeakBody"),
        TutorialSlide("tutorialConfirmTitle", "tutorialConfirmBody"),
        TutorialSlide("tutorialPickupTitle", "tutorialPickupBody"),
        TutorialSlide("tutorialUberTitle", "tutorialUberBody")
    )

    fun openTutorial(): Unit = with(app) {
        voice.stopListening()
        stopPrompt()
        step = 0
        message = ""
        screen = AppScreen.Tutorial
    }

    fun finishTutorial(): Unit = with(app) {
        stopPrompt()
        step = 0
        message = ""
        screen = AppScreen.Settings
    }
}
