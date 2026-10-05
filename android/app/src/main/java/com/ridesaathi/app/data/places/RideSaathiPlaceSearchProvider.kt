package com.ridesaathi.app.data.places

import com.ridesaathi.app.data.api.ApiFailure
import com.ridesaathi.app.data.api.OnboardingApi
import com.ridesaathi.app.domain.model.PlaceCandidate
import com.ridesaathi.app.domain.search.PlaceSearchException
import com.ridesaathi.app.domain.search.PlaceSearchFailure
import com.ridesaathi.app.domain.search.PlaceSearchProvider

/** Predictions carry provider identity; only the selected prediction requests details. */
class RideSaathiPlaceSearchProvider(
    private val baseUrl: String,
    private val center: PlaceCandidate? = null,
    private val api: OnboardingApi
) : PlaceSearchProvider {
    override fun search(query: String, language: String): List<PlaceCandidate> {
        if (baseUrl.isBlank()) throw PlaceSearchException(PlaceSearchFailure.NOT_CONFIGURED)
        val location = center?.takeIf {
            it.latitude.isFinite() && it.longitude.isFinite() &&
                it.latitude in -90.0..90.0 && it.longitude in -180.0..180.0
        } ?: throw PlaceSearchException(PlaceSearchFailure.LOCATION_REQUIRED)
        return try { api.autocomplete(query, language, location) }
        catch (error: ApiFailure) {
            throw PlaceSearchException(when (error.code) {
                "LOCATION_REQUIRED" -> PlaceSearchFailure.LOCATION_REQUIRED
                "UNAUTHENTICATED", "USER_NOT_FOUND" -> PlaceSearchFailure.ACCESS_DENIED
                "RATE_LIMITED" -> PlaceSearchFailure.QUOTA
                "PLACES_UPSTREAM_ERROR", "INVALID_RESPONSE" -> PlaceSearchFailure.INVALID_RESPONSE
                else -> PlaceSearchFailure.UNAVAILABLE
            })
        }
    }
}
