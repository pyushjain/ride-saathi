package com.ridesaathi.app.data.places

import androidx.test.ext.junit.runners.AndroidJUnit4
import com.ridesaathi.app.data.api.OnboardingApi
import com.ridesaathi.app.domain.model.PlaceCandidate
import com.ridesaathi.app.domain.search.PlaceSearchException
import com.ridesaathi.app.domain.search.PlaceSearchFailure
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import java.io.ByteArrayInputStream
import java.net.HttpURLConnection

@RunWith(AndroidJUnit4::class)
class RideSaathiPlaceSearchProviderTest {
    @Test fun authenticatedPredictionsCarryCoordinatesAndRequireDeviceLocation() {
        val api = OnboardingApi("https://api.example.com", { "firebase-token" }, open = { url ->
            object : HttpURLConnection(url) {
                override fun connect() {}
                override fun disconnect() {}
                override fun usingProxy() = false
                override fun getResponseCode(): Int {
                    assertEquals("Bearer firebase-token", getRequestProperty("Authorization"))
                    assertTrue(url.query.contains("q=ab"))
                    assertTrue(url.query.contains("latitude=17.4"))
                    assertTrue(url.query.contains("longitude=78.5"))
                    return 200
                }
                override fun getInputStream() = ByteArrayInputStream("""{"provider":"ola","suggestions":[{"provider":"ola","provider_place_id":"id","primary_text":"Clinic","secondary_text":null,"formatted_address":"Clinic","latitude":17.4,"longitude":78.5}],"attributions":[]}""".toByteArray())
            }
        })
        val provider = RideSaathiPlaceSearchProvider("https://api.example.com", PlaceCandidate("", 17.4, 78.5), api = api)
        val result = provider.search(" ab ", "en").single()
        assertTrue(result.latitude.isFinite() && result.longitude.isFinite())
        assertEquals("ola", result.provider)
    }

    @Test fun refusesSearchWithoutCurrentLocation() {
        var called = false
        val api = OnboardingApi("https://api.example.com", { "token" }, open = {
            called = true
            error("API must not be called")
        })
        val provider = RideSaathiPlaceSearchProvider("https://api.example.com", center = null, api = api)
        try {
            provider.search("Clinic", "en")
            fail("Expected location requirement")
        } catch (error: PlaceSearchException) {
            assertEquals(PlaceSearchFailure.LOCATION_REQUIRED, error.reason)
        }
        assertFalse(called)
    }
}
