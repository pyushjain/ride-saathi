package com.ridesaathi.app.preview

import androidx.compose.runtime.Composable
import androidx.compose.ui.tooling.preview.Preview
import com.android.tools.screenshot.PreviewTest

@PreviewTest
@Preview(widthDp = 390, heightDp = 780)
@Composable fun AuthenticationSetup() = AuthenticationPreview()

@PreviewTest
@Preview(widthDp = 390, heightDp = 720)
@Composable fun AuthenticationDesignReference() = AuthenticationVariant()

@PreviewTest
@Preview(widthDp = 320, heightDp = 640, fontScale = 1.4f)
@Composable fun AuthenticationLargeText() = AuthenticationVariant()

@PreviewTest
@Preview(widthDp = 390, heightDp = 780)
@Composable fun AuthenticationHindi() = AuthenticationVariant("hi")

@PreviewTest
@Preview(widthDp = 390, heightDp = 780)
@Composable fun AuthenticationTelugu() = AuthenticationVariant("te")

@PreviewTest
@Preview(widthDp = 390, heightDp = 720)
@Composable fun AuthenticationBusy() = AuthenticationVariant(busy = true)

@PreviewTest
@Preview(widthDp = 390, heightDp = 780)
@Composable fun PermissionsSetup() = PermissionsPreview()

@PreviewTest
@Preview(widthDp = 320, heightDp = 640, fontScale = 1.4f)
@Composable fun PermissionsSetupLargeText() = PermissionsLargeTextPreview()

@PreviewTest
@Preview(widthDp = 390, heightDp = 780)
@Composable fun EverydayPlacesSetup() = EverydayPlacesPreview()
