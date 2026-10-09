package com.ridesaathi.app.feature.home

/** Reuse only a recent, accurate fix for admission. Handoff still requests fresh GPS. */
internal fun reusableVoiceLocation(hasAccuracy: Boolean, accuracy: Float, ageMillis: Long,
    latitude: Double, longitude: Double): Boolean =
    hasAccuracy && accuracy.isFinite() && accuracy in 0f..200f && ageMillis in 0..30_000 &&
        latitude.isFinite() && longitude.isFinite() && latitude in -90.0..90.0 && longitude in -180.0..180.0
