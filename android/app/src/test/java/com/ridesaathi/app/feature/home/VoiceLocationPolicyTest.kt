package com.ridesaathi.app.feature.home

import org.junit.Assert.*
import org.junit.Test

class VoiceLocationPolicyTest {
    @Test fun reusesOnlyRecentAccurateValidFixes() {
        assertTrue(reusableVoiceLocation(true, 20f, 30_000, 17.4, 78.5))
        assertFalse(reusableVoiceLocation(true, 20f, 30_001, 17.4, 78.5))
        assertFalse(reusableVoiceLocation(true, 20f, -1, 17.4, 78.5))
        assertFalse(reusableVoiceLocation(false, 20f, 0, 17.4, 78.5))
        assertFalse(reusableVoiceLocation(true, 201f, 0, 17.4, 78.5))
        assertFalse(reusableVoiceLocation(true, Float.NaN, 0, 17.4, 78.5))
        assertFalse(reusableVoiceLocation(true, 20f, 0, 91.0, 78.5))
        assertFalse(reusableVoiceLocation(true, 20f, 0, 17.4, Double.NaN))
    }
}
