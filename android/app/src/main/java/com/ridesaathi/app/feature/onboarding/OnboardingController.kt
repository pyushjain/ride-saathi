package com.ridesaathi.app.feature.onboarding

import android.os.Bundle
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.ridesaathi.app.AppSession
import com.ridesaathi.app.feature.tutorial.onboardingSlides
import com.ridesaathi.app.navigation.AppScreen

internal enum class OnboardingStep(val titleKey: String, val hintKey: String, val icon: String) {
    Language("language", "onboardingLanguageHint", "language"),
    Introduction("watchIntro", "setupHint", "mic"),
    Name("onboardingNameTitle", "onboardingNameHint", "person"),
    Home("onboardingHomeTitle", "onboardingHomeHint", "home"),
    Places("onboardingPlacesTitle", "onboardingPlacesHint", "pin"),
    Authentication("signInTitle", "signInHint", "person"),
    Permissions("permissionsTitle", "permissionsHint", "pin")
}

internal class OnboardingController(private val app: AppSession) {
    private val restored = app.activity.savedStateRegistry.consumeRestoredStateForKey("onboarding")
    var step by mutableStateOf(
        OnboardingStep.entries.getOrNull(restored?.getInt("step") ?: -1)
            ?: if (app.profile.introSeen) OnboardingStep.Authentication else OnboardingStep.Language
    )
        private set
    var introPage by mutableIntStateOf((restored?.getInt("introPage") ?: 0).coerceIn(0, onboardingSlides().lastIndex))
        private set

    init {
        app.activity.savedStateRegistry.registerSavedStateProvider("onboarding") {
            Bundle().apply {
                putInt("step", step.ordinal)
                putInt("introPage", introPage)
            }
        }
    }

    fun updateName(name: String) = with(app) {
        profile = profile.copy(name = name.take(80))
        message = ""
    }

    fun showAuthentication() {
        step = OnboardingStep.Authentication
        app.screen = AppScreen.Onboarding
    }

    fun restore(serverStep: String) = with(app) {
        step = when (serverStep) {
            "home" -> if (!store.permissionsReviewed() || !permissions.hasLocation()) OnboardingStep.Permissions else OnboardingStep.Home
            "saved_places" -> OnboardingStep.Places
            else -> OnboardingStep.Name
        }
        screen = if (serverStep == "completed") AppScreen.Home else AppScreen.Onboarding
    }

    var locationGranted by mutableStateOf(app.permissions.hasLocation())
        private set
    var microphoneGranted by mutableStateOf(app.permissions.hasMicrophone())
        private set
    var permissionBusy by mutableStateOf(false)
        private set

    fun refreshPermissions() {
        locationGranted = app.permissions.hasLocation()
        microphoneGranted = app.permissions.hasMicrophone()
    }

    fun requestLocation() = with(app) {
        if (permissionBusy) return@with
        permissionBusy = true
        permissions.requestPickup { granted ->
            permissionBusy = false
            refreshPermissions()
            message = if (granted) "" else word("locationDenied")
        }
    }

    fun requestMicrophone() = with(app) {
        if (permissionBusy) return@with
        permissionBusy = true
        permissions.requestMicrophone { granted ->
            permissionBusy = false
            refreshPermissions()
            message = if (granted) "" else word("micDenied")
        }
    }

    fun back() = with(app) {
        if (account.busy || permissionBusy) return@with
        stopPrompt()
        message = ""
        when (step) {
            OnboardingStep.Language -> Unit
            OnboardingStep.Introduction -> if (introPage > 0) introPage-- else step = OnboardingStep.Language
            OnboardingStep.Authentication -> step = OnboardingStep.Introduction
            OnboardingStep.Name -> step = OnboardingStep.Authentication
            OnboardingStep.Permissions -> account.move("profile")
            OnboardingStep.Home -> step = OnboardingStep.Permissions
            OnboardingStep.Places -> account.move("home")
        }
    }

    fun next() = with(app) {
        if (account.busy || permissionBusy) return@with
        stopPrompt()
        message = ""
        when (step) {
            OnboardingStep.Language -> step = OnboardingStep.Introduction
            OnboardingStep.Introduction -> {
                val slides = onboardingSlides()
                if (introPage < slides.lastIndex) introPage++
                else {
                    profile = profile.copy(introSeen = true, tutorialSeen = true)
                    store.saveProfile(profile)
                    step = OnboardingStep.Authentication
                }
            }
            OnboardingStep.Authentication -> account.connect { restore(account.serverStep) }
            OnboardingStep.Permissions -> {
                refreshPermissions()
                if (!locationGranted) requestLocation()
                else {
                    store.markPermissionsReviewed()
                    step = OnboardingStep.Home
                }
            }
            OnboardingStep.Name -> {
                if (profile.name.isBlank()) message = word("name")
                else account.move("home", profile.name)
            }
            OnboardingStep.Home -> {
                if (places.any { it.isHome }) account.move("saved_places")
                else editor.openEditor(null, true)
            }
            OnboardingStep.Places -> finish()
        }
    }

    fun finish() = with(app) {
        when {
            profile.name.isBlank() -> { step = OnboardingStep.Name; message = word("name") }
            places.none { it.isHome } -> { step = OnboardingStep.Home; message = word("homeRequired") }
            else -> {
                account.move("completed")
            }
        }
    }
}
