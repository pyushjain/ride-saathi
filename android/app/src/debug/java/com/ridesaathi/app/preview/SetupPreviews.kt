package com.ridesaathi.app.preview

import androidx.compose.runtime.Composable
import androidx.compose.ui.tooling.preview.Preview
import com.ridesaathi.app.core.ui.theme.RideTheme
import com.ridesaathi.app.feature.onboarding.AuthenticationScreen
import com.ridesaathi.app.feature.onboarding.PermissionsScreen
import com.ridesaathi.app.feature.onboarding.EverydayPlacesScreen
import com.ridesaathi.app.localization.Words

@Preview(widthDp = 390, heightDp = 780, showBackground = true)
@Composable
fun AuthenticationPreview() = RideTheme {
    AuthenticationScreen({ Words.get("en", it) }, {})
}

@Composable
internal fun AuthenticationVariant(language: String = "en", busy: Boolean = false) = RideTheme {
    AuthenticationScreen({ Words.get(language, it) }, {}, busy)
}

@Preview(widthDp = 390, heightDp = 780, showBackground = true)
@Composable
fun PermissionsPreview() = RideTheme {
    PermissionsScreen(false, false, false, { Words.get("en", it) }, {}, {}, {})
}

@Preview(widthDp = 320, heightDp = 640, fontScale = 1.4f, showBackground = true)
@Composable
fun PermissionsLargeTextPreview() = RideTheme {
    PermissionsScreen(true, false, false, { Words.get("hi", it) }, {}, {}, {})
}

@Preview(widthDp = 390, heightDp = 780, showBackground = true)
@Composable
fun EverydayPlacesPreview() = RideTheme {
    EverydayPlacesScreen(emptyList(), { Words.get("en", it) }, {}, {}, {})
}
