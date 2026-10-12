package com.ridesaathi.app.data.api

import com.ridesaathi.app.data.local.LocalStore
import com.ridesaathi.app.domain.model.Profile
import com.ridesaathi.app.domain.model.SavedPlace
import org.junit.Assert.*
import org.junit.Test
import java.util.UUID

class LegacyImportTest {
    @Test fun preservesVoiceAliasesAndStableIdentifiersAcrossRetries() {
        val place = SavedPlace(name = "Doctor", aliases = listOf("hospital", "दवाखाना"), address = "Hyderabad", latitude = 17.4, longitude = 78.4)
        val snapshot = UUID.randomUUID().toString()
        val first = legacyImport(snapshot, Profile(name = "Asha"), listOf(place))
        val second = legacyImport(snapshot, Profile(name = "Asha"), listOf(place))
        assertEquals(first.toString(), second.toString())
        assertEquals(place.id, first.getJSONArray("places").getJSONObject(0).getString("client_id"))
        assertEquals("दवाखाना", first.getJSONArray("places").getJSONObject(0).getJSONArray("aliases").getString(1))
    }
    @Test fun invalidLegacyEntriesCannotBlockValidPlacesAndSourceIsUnchanged() {
        val home = SavedPlace(name = "Home", aliases = emptyList(), address = "Hyderabad", latitude = 17.4, longitude = 78.4, isHome = true)
        val bad = home.copy(id = "legacy-invalid", latitude = Double.NaN)
        val places = listOf(home, bad)
        val request = legacyImport(UUID.randomUUID().toString(), Profile(name = " "), places)
        assertFalse(request.has("display_name"))
        assertEquals(1, request.getJSONArray("places").length())
        assertEquals(2, places.size)
        assertTrue(bad.latitude.isNaN())
    }
    @Test fun accountCacheRoundtripRetainsAliasesHomeAndRetryIds() {
        val places = listOf(SavedPlace(name = "Home", aliases = listOf("घर"), address = "Hyderabad", latitude = 17.4, longitude = 78.4, isHome = true, clientId = UUID.randomUUID().toString()))
        assertEquals(places, LocalStore.parsePlaces(LocalStore.serializePlaces(places)))
    }
}
