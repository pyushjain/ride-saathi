package com.ridesaathi.app.preview

import androidx.compose.runtime.Composable
import androidx.compose.ui.tooling.preview.Preview
import com.android.tools.screenshot.PreviewTest

@PreviewTest
@Preview(widthDp = 360, heightDp = 780)
@Composable fun VoiceChoices() = VoiceBookingPreview()

@PreviewTest
@Preview(widthDp = 320, heightDp = 640, fontScale = 1.4f)
@Composable fun VoiceChoicesLargeText() = VoiceBookingPreview()

@PreviewTest
@Preview(widthDp = 360, heightDp = 780)
@Composable fun VoiceConfirmation() = VoiceBookingPreview("AWAITING_CONFIRMATION")

@PreviewTest
@Preview(widthDp = 360, heightDp = 780)
@Composable fun VoiceListening() = VoiceBookingPreview("AWAITING_DESTINATION")

@PreviewTest
@Preview(widthDp = 360, heightDp = 780)
@Composable fun VoiceConnectingOnBooking() = VoiceBookingPreview("CONNECTING")

@PreviewTest
@Preview(widthDp = 360, heightDp = 780)
@Composable fun VoicePickup() = VoiceBookingPreview("WAITING_FOR_LOCATION")

@PreviewTest
@Preview(widthDp = 360, heightDp = 780)
@Composable fun VoiceHandoff() = VoiceBookingPreview("HANDOFF_READY")

@PreviewTest
@Preview(widthDp = 360, heightDp = 780)
@Composable fun VoiceConfirmationHindi() = VoiceBookingPreview("AWAITING_CONFIRMATION", "hi")
