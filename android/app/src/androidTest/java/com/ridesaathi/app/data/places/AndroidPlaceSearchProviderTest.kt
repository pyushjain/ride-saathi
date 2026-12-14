package com.ridesaathi.app.data.places

import android.location.Address
import com.ridesaathi.app.domain.model.PlaceCandidate
import java.util.Locale
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class AndroidPlaceSearchProviderTest {
    @Test
    fun requiresValidCoordinatesAndReadableLabel() {
        val address = Address(Locale.ENGLISH)
        address.latitude = 17.4
        address.longitude = 78.5
        assertNull(address.toCandidate())
        address.featureName = "Clinic"
        address.locality = "Hyderabad"
        assertEquals(PlaceCandidate("Clinic, Hyderabad", 17.4, 78.5), address.toCandidate())
        address.setAddressLine(0, "  Main Road ")
        address.setAddressLine(1, "Hyderabad")
        assertEquals("Main Road, Hyderabad", address.toCandidate()?.address)
        address.clearLongitude()
        assertNull(address.toCandidate())
        address.longitude = 78.5
        address.latitude = 95.0
        assertNull(address.toCandidate())
    }
}
