package com.ridesaathi.app.feature.onboarding

import androidx.compose.animation.AnimatedContent
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.platform.LocalInspectionMode
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import com.ridesaathi.app.AppSession
import com.ridesaathi.app.core.ui.components.*
import com.ridesaathi.app.core.ui.theme.*
import com.ridesaathi.app.domain.model.Profile
import com.ridesaathi.app.domain.model.SavedPlace
import com.ridesaathi.app.feature.tutorial.TutorialController
import com.ridesaathi.app.feature.tutorial.onboardingSlides

@Composable
internal fun OnboardingScreen(
    step: OnboardingStep, introPage: Int, slides: List<TutorialController.TutorialSlide>,
    profile: Profile, places: List<SavedPlace>, uberInstalled: Boolean,
    word: (String) -> String, onNameChange: (String) -> Unit,
    onLanguageChange: (String) -> Unit, onSpeak: (String) -> Unit,
    onNext: () -> Unit, onEdit: (SavedPlace) -> Unit,
    onAddPlace: () -> Unit, onInstall: () -> Unit, modifier: Modifier = Modifier,
    locationGranted: Boolean = false, microphoneGranted: Boolean = false,
    permissionBusy: Boolean = false, onLocation: () -> Unit = {}, onMicrophone: () -> Unit = {},
    onAddSuggestedPlace: (String) -> Unit = { onAddPlace() }, authenticationBusy: Boolean = false
) {
    val focus = LocalFocusManager.current
    val next = { focus.clearFocus(); onNext() }
    val home = places.firstOrNull { it.isHome }
    LaunchedEffect(step, introPage, profile.language) {
        if (step == OnboardingStep.Introduction) slides.getOrNull(introPage)?.let {
            onSpeak("${word(it.titleKey)}. ${word(it.bodyKey)}")
        }
    }
    Box(modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
        AnimatedContent(step, label = "setupPage", modifier = Modifier.widthIn(max = 600.dp).fillMaxSize()) { active ->
            when (active) {
                OnboardingStep.Language -> LanguageSetupScreen(profile.language, word, onLanguageChange, next)
                OnboardingStep.Authentication -> AuthenticationScreen(word, next, authenticationBusy)
                OnboardingStep.Permissions -> PermissionsScreen(
                    locationGranted, microphoneGranted, permissionBusy, word, onLocation, onMicrophone, next
                )
                OnboardingStep.Name -> SetupPage(
                    word("onboardingNameTitle"), word("onboardingNameHint"), word("continue"), next,
                    enabled = profile.name.isNotBlank(), artwork = { NameIllustration(Modifier.widthIn(max = 360.dp)) }
                ) { NameEntry(profile.name, word, onNameChange, next) }
                OnboardingStep.Places -> EverydayPlacesScreen(places, word, onEdit, onAddSuggestedPlace, next)
                OnboardingStep.Home -> if (home == null) HomeSetupContent(word, next) else SetupPage(
                    word("onboardingHomeTitle"), word("onboardingHomeHint"), word("continue"), next,
                    artwork = { HomeIllustration(Modifier.widthIn(max = 320.dp)) }
                ) { PlaceRow(home, word) { onEdit(home) } }
                OnboardingStep.Introduction -> {
                    val slide = slides[introPage]
                    val replay = { onSpeak("${word(slide.titleKey)}. ${word(slide.bodyKey)}") }
                    when {
                        introPage == 0 -> OpeningSlide(word(slide.titleKey), word(slide.bodyKey), slides.size, word, replay, next)
                        introPage == 1 -> FamilySetupSlide(slides.size, word, replay, next)
                        slide.titleKey == "tutorialSpeakTitle" -> SayPlaceSlide(introPage, slides.size, word, onSpeak, next)
                        slide.titleKey == "tutorialPickupTitle" -> PickupSlide(introPage, slides.size, word, onSpeak, next)
                        slide.titleKey == "tutorialUberTitle" -> UberFinishSlide(introPage, slides.size, word, onSpeak, next)
                        else -> SetupPage(word(slide.titleKey), word(slide.bodyKey), word("continue"), next,
                            artwork = { BookingIllustration(Modifier.widthIn(max = 420.dp).clickable(onClickLabel = word("replayAudio"), onClick = replay)) }) {
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                slides.indices.forEach { index ->
                                    Box(Modifier.size(8.dp).clip(CircleShape).background(if (index == introPage) RideColors.Emerald else RideColors.Border))
                                }
                            }
                            if (!uberInstalled) RideSecondaryButton(word("install"), onInstall, icon = "uber")
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun NameEntry(name: String, word: (String) -> String, onChange: (String) -> Unit, onNext: () -> Unit) {
    val requester = remember { FocusRequester() }
    val inspection = LocalInspectionMode.current
    val keyboard = LocalSoftwareKeyboardController.current
    LaunchedEffect(Unit) {
        if (!inspection) { requester.requestFocus(); keyboard?.show() }
    }
    RideSearchField(name, onChange, word("name"), icon = "person", focusRequester = requester, imeAction = ImeAction.Next,
        keyboardActions = KeyboardActions(onNext = { if (name.isNotBlank()) onNext() }),
        trailing = {
            if (name.isNotEmpty()) IconButton(onClick = { onChange("") }, modifier = Modifier.semantics { contentDescription = word("clear") }) {
                RideIcon("close", Modifier.size(18.dp), RideColors.Slate)
            }
        })
}

@Composable
internal fun SetupHeading(title: String, body: String, modifier: Modifier = Modifier, titleSize: Int = 32, bodySize: Int = 17, textAlign: TextAlign = TextAlign.Center) {
    Column(modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(title, color = RideColors.Navy, style = MaterialTheme.typography.headlineLarge.copy(fontSize = titleSize.sp, lineHeight = (titleSize + 3).sp), textAlign = textAlign, modifier = Modifier.fillMaxWidth().semantics { heading() })
        Text(body, style = MaterialTheme.typography.bodyLarge.copy(fontSize = bodySize.sp, lineHeight = (bodySize + 6).sp), color = RideColors.Slate, textAlign = textAlign, modifier = Modifier.fillMaxWidth())
    }
}

@Composable
internal fun AppSession.OnboardingRoute(modifier: Modifier = Modifier) {
    DisposableEffect(Unit) { onDispose { stopPrompt() } }
    OnboardingScreen(
        step = onboarding.step,
        introPage = onboarding.introPage,
        slides = onboardingSlides(),
        profile = profile,
        places = places,
        uberInstalled = uberInstalled(),
        word = ::word,
        onNameChange = onboarding::updateName,
        onLanguageChange = ::selectLanguage,
        onSpeak = { speak(it) },
        onNext = onboarding::next,
        onEdit = { editor.openEditor(it, it.isHome) },
        onAddPlace = { editor.openEditor(null, false) },
        onInstall = ::openStore,
        modifier = modifier,
        locationGranted = onboarding.locationGranted,
        microphoneGranted = onboarding.microphoneGranted,
        permissionBusy = onboarding.permissionBusy,
        authenticationBusy = account.busy,
        onLocation = onboarding::requestLocation,
        onMicrophone = onboarding::requestMicrophone,
        onAddSuggestedPlace = { label ->
            editor.openEditor(null, false)
            editor.state.draftName = label
        }
    )
}
