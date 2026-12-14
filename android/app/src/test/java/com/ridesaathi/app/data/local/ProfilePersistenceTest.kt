package com.ridesaathi.app.data.local

import com.ridesaathi.app.data.local.LocalStore
import com.ridesaathi.app.domain.model.Profile
import org.junit.Assert.assertEquals
import org.junit.Test

class ProfilePersistenceTest {
    @Test
    fun olderProfilesWithTutorialFlagsStillLoad() {
        val profile = LocalStore.parseProfile(
            """{"name":"Pilot","language":"hi","completed":true,"introSeen":true,"tutorialSeen":true}"""
        )

        assertEquals(Profile(name = "Pilot", language = "hi", completed = true), profile)
    }

    @Test
    fun profileRoundTripsThroughJson() {
        val original = Profile(name = "Pilot", language = "te", completed = true)

        val parsed = LocalStore.parseProfile(LocalStore.serializeProfile(original))

        assertEquals(original, parsed)
    }
}
