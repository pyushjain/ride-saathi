package com.ridesaathi.app

import com.ridesaathi.app.core.permissions.AppPermissions
import com.ridesaathi.app.data.places.AndroidPlaceSearchProvider
import com.ridesaathi.app.domain.model.PlaceCandidate
import com.ridesaathi.app.domain.search.PlaceSearchProvider

/** Small injection seam shared by address, destination, and shared-location searches. */
internal class AppDependencies(context: android.content.Context, permissions: AppPermissions) {
    var searchProvider: (PlaceCandidate) -> PlaceSearchProvider = { center ->
        AndroidPlaceSearchProvider(context, center)
    }
    var destinationSearchProvider: (PlaceCandidate) -> PlaceSearchProvider = { center ->
        AndroidPlaceSearchProvider(context, center)
    }
    var destinationLocationLookup: ((PlaceCandidate?) -> Unit) -> (() -> Unit) =
        permissions::lookupSearchLocation
}
