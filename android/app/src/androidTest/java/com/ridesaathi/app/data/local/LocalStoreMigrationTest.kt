package com.ridesaathi.app.data.local

import android.content.Context
import androidx.test.platform.app.InstrumentationRegistry
import com.ridesaathi.app.domain.model.*
import org.junit.Assert.*
import org.junit.Test

class LocalStoreMigrationTest {
    @Test fun originalV0DataSurvivesCloudReplacementLogoutAndAccountSwitch() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        check(context.packageName.endsWith(".qa"))
        val prefs = context.getSharedPreferences("ride_saathi", Context.MODE_PRIVATE)
        prefs.edit().clear().commit()
        val legacy = listOf(SavedPlace(name = "Home", aliases = listOf("घर"), address = "Old Home", latitude = 17.4, longitude = 78.4, isHome = true))
        val profile = Profile("Asha", "hi", true)
        val raw = LocalStore.serializePlaces(legacy)
        prefs.edit().putString("profile", LocalStore.serializeProfile(profile)).putString("places", raw).commit()
        val store = LocalStore(context)
        assertEquals(legacy, store.legacyPlaces())
        store.bindAccount("alice")
        assertTrue(store.claimLegacy("alice"))
        store.saveAccount(profile.copy(name = "Cloud Name"), listOf(legacy[0].copy(address = "Cloud Home")))
        store.markLegacyImported()
        store.bindAccount(null)
        assertTrue(store.places().isEmpty())
        store.bindAccount("bob")
        assertFalse(store.claimLegacy("bob"))
        assertFalse(store.ownsLegacy())
        assertTrue(store.places().isEmpty())
        assertEquals("", store.profile().name)
        store.bindAccount("alice")
        assertTrue(store.legacyImported())
        assertEquals("Cloud Home", store.places().single().address)
        assertEquals(raw, prefs.getString("places", null))
        assertEquals(legacy, LocalStore(context).legacyPlaces())
    }
}
