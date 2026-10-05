package com.ridesaathi.app.domain.model

/** A normalized Ola result with coordinates supplied by autocomplete. */
data class PlaceCandidate(
    val address: String, val latitude: Double, val longitude: Double,
    val provider: String? = null, val providerPlaceId: String? = null,
    val attributions: List<String> = emptyList()
)
