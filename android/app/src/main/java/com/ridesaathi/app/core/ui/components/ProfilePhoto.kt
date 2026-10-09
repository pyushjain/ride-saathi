package com.ridesaathi.app.core.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalInspectionMode
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import coil3.compose.AsyncImage
import com.ridesaathi.app.core.ui.theme.RideColors

@Composable
internal fun ProfilePhoto(photoUrl: String?, description: String, modifier: Modifier = Modifier) {
    var loaded by remember(photoUrl) { mutableStateOf(false) }
    Box(
        modifier.size(56.dp).clip(CircleShape).background(RideColors.Mint)
            .semantics { contentDescription = description },
        contentAlignment = Alignment.Center
    ) {
        if (!loaded) RideIcon("person", Modifier.size(28.dp), RideColors.Emerald)
        if (!photoUrl.isNullOrBlank() && !LocalInspectionMode.current) {
            AsyncImage(
                model = photoUrl,
                contentDescription = null,
                contentScale = ContentScale.Crop,
                modifier = Modifier.matchParentSize(),
                onLoading = { loaded = false },
                onSuccess = { loaded = true },
                onError = { loaded = false }
            )
        }
    }
}
