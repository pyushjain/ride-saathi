package com.ridesaathi.app.data.places

import android.content.Context
import android.location.Address
import android.location.Geocoder
import com.ridesaathi.app.domain.model.PlaceCandidate
import com.ridesaathi.app.domain.search.PlaceSearchException
import com.ridesaathi.app.domain.search.PlaceSearchFailure
import com.ridesaathi.app.domain.search.PlaceSearchProvider
import com.ridesaathi.app.domain.search.SearchBoundary
import com.ridesaathi.app.localization.languageLocale
import kotlin.math.cos

/** Called on the existing search worker threads. No Ride Saathi server or app key. */
internal class AndroidPlaceSearchProvider(
    private val context: Context,
    private val center: PlaceCandidate
) : PlaceSearchProvider {
    // The blocking overload also works on API 26–32. Never call it on the UI thread.
    @Suppress("DEPRECATION")
    override fun search(query: String, language: String): List<PlaceCandidate> {
        val text = query.trim()
        if (text.length < 3) return emptyList()
        if (!SearchBoundary.valid(center)) throw PlaceSearchException(PlaceSearchFailure.LOCATION_REQUIRED)
        if (!Geocoder.isPresent()) throw PlaceSearchException(PlaceSearchFailure.UNAVAILABLE)
        val geocoder = Geocoder(context, languageLocale(language.substringBefore('-')))
        // Bias results to the local area. All three callers apply the exact radius afterwards.
        val lat = center.latitude
        val lon = center.longitude
        val dy = SearchBoundary.RADIUS_METERS / 110_000.0
        val dx = dy / cos(Math.toRadians(lat)).coerceAtLeast(0.001)
        val results = geocoder.getFromLocationName(
            text, 10, (lat - dy).coerceAtLeast(-90.0), (lon - dx).coerceAtLeast(-180.0),
            (lat + dy).coerceAtMost(90.0), (lon + dx).coerceAtMost(180.0)
        )
        return results.orEmpty().mapNotNull { it.toCandidate() }.distinct()
    }
}

internal fun Address.toCandidate(): PlaceCandidate? {
    if (!hasLatitude() || !hasLongitude()) return null
    val label = (0..maxAddressLineIndex).mapNotNull { getAddressLine(it)?.trim() }
        .filter { it.isNotBlank() }.joinToString(", ").ifBlank {
            listOfNotNull(featureName, subLocality, locality, adminArea).distinct().joinToString(", ")
        }
    if (label.isBlank()) return null
    return PlaceCandidate(label, latitude, longitude).takeIf(SearchBoundary::valid)
}
