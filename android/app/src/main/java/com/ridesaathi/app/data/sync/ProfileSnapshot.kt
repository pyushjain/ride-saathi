package com.ridesaathi.app.data.sync

import com.ridesaathi.app.data.local.LocalStore
import com.ridesaathi.app.domain.model.Profile
import com.ridesaathi.app.domain.model.SavedPlace
import org.json.JSONArray
import org.json.JSONObject

internal data class ProfileSnapshot(val revision: Long, val profile: Profile, val places: List<SavedPlace>) {
    fun json(): String = JSONObject()
        .put("revision", revision)
        .put("profile", JSONObject(LocalStore.serializeProfile(profile)))
        .put("places", JSONArray().apply {
            places.forEach { place -> put(JSONObject()
                .put("id", place.id).put("name", place.name).put("aliases", JSONArray(place.aliases))
                .put("address", place.address).put("latitude", place.latitude)
                .put("longitude", place.longitude).put("isHome", place.isHome)) }
        }).toString()
}

internal enum class SyncStatus(val textKey: String) {
    Pending("syncPending"), Syncing("syncInProgress"), Synced("syncComplete"),
    Unavailable("syncUnavailable"), Conflict("syncConflict")
}

internal interface ProfileSyncStore {
    fun snapshot(): ProfileSnapshot
    fun acknowledgedRevision(): Long
    fun token(): String
    fun acknowledge(revision: Long)
}

internal fun interface ProfileTransport {
    fun upload(token: String, snapshot: ProfileSnapshot): Long
}

/** A response can acknowledge only the snapshot sent, never newer local edits. */
internal class SyncOnce(private val store: ProfileSyncStore, private val transport: ProfileTransport) {
    fun run(): Boolean {
        val snapshot = store.snapshot()
        if (snapshot.revision <= store.acknowledgedRevision()) return true
        val acknowledged = transport.upload(store.token(), snapshot)
        if (acknowledged != snapshot.revision) throw SyncFailure(409)
        store.acknowledge(acknowledged)
        return store.snapshot().revision <= store.acknowledgedRevision()
    }
}
