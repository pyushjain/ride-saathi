package com.ridesaathi.app.data.local

import android.content.Context
import com.ridesaathi.app.data.places.ProviderEndpoints
import com.ridesaathi.app.domain.model.Profile
import com.ridesaathi.app.domain.model.SavedPlace
import org.json.JSONArray
import org.json.JSONObject

class LocalStore(context: Context) {
    private val prefs = context.getSharedPreferences("ride_saathi", Context.MODE_PRIVATE)
    var onChanged: (() -> Unit)? = null

    internal fun syncSnapshot(): com.ridesaathi.app.data.sync.ProfileSnapshot = synchronized(syncLock) {
        com.ridesaathi.app.data.sync.ProfileSnapshot(prefs.getLong("sync_revision", 1L), profile(), places())
    }

    fun permissionsReviewed(): Boolean = prefs.getBoolean("permissions_reviewed", false)

    fun markPermissionsReviewed() {
        prefs.edit().putBoolean("permissions_reviewed", true).apply()
    }

    fun mapEndpoint(): String =
        prefs.getString("map_endpoint", ProviderEndpoints.MAP) ?: ProviderEndpoints.MAP

    fun profile(): Profile = try {
        parseProfile(prefs.getString("profile", "{}") ?: "{}")
    } catch (_: Exception) {
        Profile()
    }

    fun saveProfile(profile: Profile) {
        synchronized(syncLock) {
            prefs.edit().putString("profile", serializeProfile(profile))
                .putLong("sync_revision", prefs.getLong("sync_revision", 1L) + 1).apply()
        }
        onChanged?.invoke()
    }

    fun places(): List<SavedPlace> = try {
        val items = JSONArray(prefs.getString("places", "[]") ?: "[]")
        (0 until items.length()).map { index ->
            val item = items.getJSONObject(index)
            val aliases = item.optJSONArray("aliases") ?: JSONArray()
            SavedPlace(
                id = item.getString("id"), name = item.getString("name"),
                aliases = (0 until aliases.length()).map { aliases.getString(it) },
                address = item.getString("address"), latitude = item.getDouble("latitude"),
                longitude = item.getDouble("longitude"), isHome = item.optBoolean("isHome"),
                provider = item.optString("provider").takeIf { it.isNotBlank() && it != "null" },
                providerPlaceId = item.optString("providerPlaceId").takeIf { it.isNotBlank() && it != "null" }
            )
        }
    } catch (_: Exception) {
        emptyList()
    }

    fun savePlaces(places: List<SavedPlace>) {
        val items = JSONArray()
        places.forEach { place ->
            items.put(
                JSONObject().put("id", place.id).put("name", place.name)
                    .put("aliases", JSONArray(place.aliases)).put("address", place.address)
                    .put("latitude", place.latitude).put("longitude", place.longitude)
                    .put("isHome", place.isHome).put("provider", place.provider).put("providerPlaceId", place.providerPlaceId)
            )
        }
        synchronized(syncLock) {
            prefs.edit().putString("places", items.toString())
                .putLong("sync_revision", prefs.getLong("sync_revision", 1L) + 1).apply()
        }
        onChanged?.invoke()
    }

    companion object {
        private val syncLock = Any()
        fun parseProfile(json: String): Profile {
            val data = JSONObject(json)
            return Profile(
                name = data.optString("name"),
                language = data.optString("language", "en"),
                completed = data.optBoolean("completed"),
                introSeen = data.optBoolean("introSeen"),
                tutorialSeen = data.optBoolean("tutorialSeen"),
                photoUrl = data.optString("photoUrl").takeIf { it.isNotBlank() && it != "null" }
            )
        }

        fun serializeProfile(profile: Profile): String =
            JSONObject()
                .put("name", profile.name)
                .put("language", profile.language)
                .put("completed", profile.completed)
                .put("introSeen", profile.introSeen)
                .put("tutorialSeen", profile.tutorialSeen)
                .put("photoUrl", profile.photoUrl)
                .toString()
    }
}
