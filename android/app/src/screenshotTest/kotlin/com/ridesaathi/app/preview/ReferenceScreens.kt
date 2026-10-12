package com.ridesaathi.app.preview

import androidx.compose.runtime.Composable
import androidx.compose.ui.tooling.preview.Preview
import com.android.tools.screenshot.PreviewTest

// Real feature screens at normal, compact, keyboard-reduced and large-text viewports.

@PreviewTest
@Preview(widthDp = 390, heightDp = 780, fontScale = 1f)
@Composable fun IntroReference() = IntroPreview()

@PreviewTest
@Preview(widthDp = 390, heightDp = 650, fontScale = 1f)
@Composable fun IntroDesignReference() = IntroPreview()

@PreviewTest
@Preview(widthDp = 320, heightDp = 640, fontScale = 1.4f)
@Composable fun IntroLargeText() = IntroPreview()

@PreviewTest
@Preview(widthDp = 780, heightDp = 390, fontScale = 1f)
@Composable fun IntroLandscape() = IntroPreview()

@PreviewTest
@Preview(widthDp = 390, heightDp = 720, fontScale = 1f)
@Composable fun FamilyDesignReference() = FamilyPreview()

@PreviewTest
@Preview(widthDp = 390, heightDp = 780, fontScale = 1f)
@Composable fun FamilyTallPhone() = FamilyPreview()

@PreviewTest
@Preview(widthDp = 320, heightDp = 640, fontScale = 1.4f)
@Composable fun FamilyLargeText() = FamilyPreview()

@PreviewTest
@Preview(widthDp = 390, heightDp = 780, fontScale = 1f)
@Composable fun FamilyHindi() = FamilyPreview("hi")

@PreviewTest
@Preview(widthDp = 390, heightDp = 780, fontScale = 1f)
@Composable fun FamilyTelugu() = FamilyPreview("te")

@PreviewTest
@Preview(widthDp = 390, heightDp = 720, fontScale = 1f)
@Composable fun SayPlaceDesignReference() = SayPlacePreview()

@PreviewTest
@Preview(widthDp = 390, heightDp = 780, fontScale = 1f)
@Composable fun SayPlaceTallPhone() = SayPlacePreview()

@PreviewTest
@Preview(widthDp = 320, heightDp = 640, fontScale = 1.4f)
@Composable fun SayPlaceLargeText() = SayPlacePreview()

@PreviewTest
@Preview(widthDp = 390, heightDp = 780, fontScale = 1f)
@Composable fun SayPlaceHindi() = SayPlacePreview("hi")

@PreviewTest
@Preview(widthDp = 390, heightDp = 780, fontScale = 1f)
@Composable fun SayPlaceTelugu() = SayPlacePreview("te")

@PreviewTest
@Preview(widthDp = 390, heightDp = 720, fontScale = 1f)
@Composable fun PickupDesignReference() = PickupPreview()

@PreviewTest
@Preview(widthDp = 390, heightDp = 780, fontScale = 1f)
@Composable fun PickupTallPhone() = PickupPreview()

@PreviewTest
@Preview(widthDp = 320, heightDp = 640, fontScale = 1.4f)
@Composable fun PickupLargeText() = PickupPreview()

@PreviewTest
@Preview(widthDp = 390, heightDp = 780, fontScale = 1f)
@Composable fun PickupHindi() = PickupPreview("hi")

@PreviewTest
@Preview(widthDp = 390, heightDp = 780, fontScale = 1f)
@Composable fun PickupTelugu() = PickupPreview("te")

@PreviewTest
@Preview(widthDp = 390, heightDp = 720, fontScale = 1f)
@Composable fun UberFinishDesignReference() = UberFinishPreview()

@PreviewTest
@Preview(widthDp = 390, heightDp = 780, fontScale = 1f)
@Composable fun UberFinishTallPhone() = UberFinishPreview()

@PreviewTest
@Preview(widthDp = 320, heightDp = 640, fontScale = 1.4f)
@Composable fun UberFinishLargeText() = UberFinishPreview()

@PreviewTest
@Preview(widthDp = 390, heightDp = 780, fontScale = 1f)
@Composable fun UberFinishHindi() = UberFinishPreview("hi")

@PreviewTest
@Preview(widthDp = 390, heightDp = 780, fontScale = 1f)
@Composable fun UberFinishTelugu() = UberFinishPreview("te")

@PreviewTest
@Preview(widthDp = 390, heightDp = 720, fontScale = 1f)
@Composable fun UberFinishNotInstalled() = UberFinishPreview(uberInstalled = false)

@PreviewTest
@Preview(widthDp = 390, heightDp = 780, fontScale = 1f)
@Composable fun LanguageReference() = LanguagePreview()

// Reference image's app viewport, excluding its decorative frame and system status bar.
@PreviewTest
@Preview(widthDp = 390, heightDp = 618, fontScale = 1f)
@Composable fun LanguageDesignReference() = LanguagePreview()

@PreviewTest
@Preview(widthDp = 390, heightDp = 424, fontScale = 1f)
@Composable fun NameReference() = NamePreview()

@PreviewTest
@Preview(widthDp = 390, heightDp = 780, fontScale = 1f)
@Composable fun SaveHomeReference() = SaveHomePreview()

@PreviewTest
@Preview(widthDp = 390, heightDp = 780, fontScale = 1f)
@Composable fun AddressReference() = AddressPreview()

@PreviewTest
@Preview(widthDp = 390, heightDp = 780, fontScale = 1f)
@Composable fun SettingsReference() = SettingsPreview()

@PreviewTest
@Preview(widthDp = 390, heightDp = 780, fontScale = 1f)
@Composable fun HomeReference() = HomePreview()

@PreviewTest
@Preview(widthDp = 360, heightDp = 640, fontScale = 1f)
@Composable fun HomeSmallPhone() = HomePreview()

@PreviewTest
@Preview(widthDp = 320, heightDp = 640, fontScale = 1.4f)
@Composable fun HomeLargeText() = HomePreview()

@PreviewTest
@Preview(widthDp = 390, heightDp = 780, fontScale = 1f)
@Composable fun HomeHindi() = HomePreview("hi")

@PreviewTest
@Preview(widthDp = 390, heightDp = 780, fontScale = 1f)
@Composable fun HomeTelugu() = HomePreview("te")

@PreviewTest
@Preview(widthDp = 320, heightDp = 640, fontScale = 1.4f)
@Composable fun LanguageLargeText() = LanguagePreview()

@PreviewTest
@Preview(widthDp = 360, heightDp = 424, fontScale = 1.4f)
@Composable fun NameLargeText() = NamePreview()

@PreviewTest
@Preview(widthDp = 360, heightDp = 640, fontScale = 1f)
@Composable fun SettingsSmallPhone() = SettingsPreview()

@PreviewTest
@Preview(widthDp = 430, heightDp = 860, fontScale = 1f)
@Composable fun HomeWidePhone() = HomePreview()

@PreviewTest
@Preview(widthDp = 360, heightDp = 424, fontScale = 1f)
@Composable fun NameEmpty() = EmptyNamePreview()

@PreviewTest
@Preview(widthDp = 390, heightDp = 780)
@Composable fun DestinationReference() = DestinationSearchPreview()

@PreviewTest
@Preview(widthDp = 320, heightDp = 640, fontScale = 1.4f)
@Composable fun DestinationLargeText() = DestinationSearchPreview()

@PreviewTest
@Preview(widthDp = 390, heightDp = 780)
@Composable fun ConfirmationReference() = ConfirmationPreview()

@PreviewTest
@Preview(widthDp = 320, heightDp = 640, fontScale = 1.4f)
@Composable fun ConfirmationLargeText() = ConfirmationPreview()
