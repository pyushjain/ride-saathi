package com.ridesaathi.app.data.api

import com.ridesaathi.app.domain.model.Profile
import com.ridesaathi.app.domain.model.SavedPlace
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

/** Invalid legacy entries stay in the backup; they cannot block valid account restoration. */
internal fun legacyImport(snapshotId: String, profile: Profile, places: List<SavedPlace>): JSONObject {
    val result = JSONObject().put("snapshot_id", snapshotId)
    profile.name.trim().takeIf { it.length in 1..80 }?.let { result.put("display_name", it) }
    val valid = places.filter { place ->
        runCatching { UUID.fromString(place.id) }.isSuccess && place.name.trim().length in 1..60 &&
            place.address.trim().length in 1..1024 && place.latitude.isFinite() && place.longitude.isFinite() &&
            place.latitude in -90.0..90.0 && place.longitude in -180.0..180.0
    }
    // Distinct snapshot keys for each batch; each server import is atomic and retry-safe.
    result.put("places", JSONArray().apply {
        valid.forEach { place -> put(JSONObject().put("client_id", place.id).put("label", place.name.trim())
            .put("is_home", place.isHome).put("formatted_address", place.address.trim())
            .put("latitude", place.latitude).put("longitude", place.longitude)
            .put("aliases", JSONArray(place.aliases.filter { it.trim().length in 1..60 }.take(20)))) }
    })
    return result
}
