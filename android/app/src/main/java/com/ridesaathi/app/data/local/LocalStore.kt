package com.ridesaathi.app.data.local

import android.content.Context
import com.ridesaathi.app.data.places.ProviderEndpoints
import com.ridesaathi.app.domain.model.Profile
import com.ridesaathi.app.domain.model.SavedPlace
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

/** Per-account cache. Original V0 data is retained permanently as a separate snapshot. */
class LocalStore(context: Context) {
    private val prefs = context.getSharedPreferences("ride_saathi", Context.MODE_PRIVATE)
    private var uid: String? = null
    private fun key(name: String) = "account_${uid ?: "guest"}_$name"

    init {
        if (!prefs.contains("legacy_snapshot")) {
            val snapshot = JSONObject().put("snapshot_id", UUID.randomUUID().toString())
                .put("profile", prefs.getString("profile", "{}"))
                .put("places", prefs.getString("places", "[]"))
            check(prefs.edit().putString("legacy_snapshot", snapshot.toString()).commit())
        }
    }

    fun bindAccount(value: String?) { uid = value }
    fun claimLegacy(value: String): Boolean {
        val owner = prefs.getString("legacy_owner", null)
        if (owner != null) return owner == value
        return prefs.edit().putString("legacy_owner", value).commit()
    }
    fun legacySnapshot() = JSONObject(prefs.getString("legacy_snapshot", "{}") ?: "{}")
    fun legacyPlaces() = runCatching { parsePlaces(legacySnapshot().optString("places", "[]")) }.getOrDefault(emptyList())
    fun legacyProfile() = runCatching { parseProfile(legacySnapshot().optString("profile", "{}")) }.getOrDefault(Profile())
    fun hasLegacyBackup() = legacyPlaces().isNotEmpty() || legacyProfile().name.isNotBlank()
    fun ownsLegacy() = uid != null && prefs.getString("legacy_owner", null) == uid
    fun legacyImported() = prefs.getBoolean(key("legacy_imported"), false)
    fun markLegacyImported() { check(prefs.edit().putBoolean(key("legacy_imported"), true).commit()) }
    fun permissionsReviewed() = prefs.getBoolean(key("permissions_reviewed"), false)
    fun markPermissionsReviewed() { prefs.edit().putBoolean(key("permissions_reviewed"), true).apply() }
    fun mapEndpoint() = prefs.getString("map_endpoint", ProviderEndpoints.MAP) ?: ProviderEndpoints.MAP

    fun profile(): Profile = runCatching {
        val fallback = legacyProfile().let { Profile(language = it.language, introSeen = it.introSeen, tutorialSeen = it.tutorialSeen) }
        parseProfile(prefs.getString(key("profile"), serializeProfile(fallback)) ?: "{}")
    }.getOrDefault(Profile())
    fun places() = runCatching { parsePlaces(prefs.getString(key("places"), "[]") ?: "[]") }.getOrDefault(emptyList())
    fun saveProfile(profile: Profile) { prefs.edit().putString(key("profile"), serializeProfile(profile)).apply() }
    fun savePlaces(places: List<SavedPlace>) { prefs.edit().putString(key("places"), serializePlaces(places)).apply() }
    /** Publish a coherent cache only once a complete account read succeeded. */
    fun saveAccount(profile: Profile, places: List<SavedPlace>) {
        prefs.edit().putString(key("profile"), serializeProfile(profile)).putString(key("places"), serializePlaces(places)).apply()
    }

    companion object {
        fun parsePlaces(json: String): List<SavedPlace> {
            val items = JSONArray(json)
            return (0 until items.length()).map { index ->
                val item = items.getJSONObject(index)
                val aliases = item.optJSONArray("aliases") ?: JSONArray()
                SavedPlace(item.getString("id"), item.getString("name"), (0 until aliases.length()).map { aliases.getString(it) },
                    item.getString("address"), item.getDouble("latitude"), item.getDouble("longitude"), item.optBoolean("isHome"), item.optString("clientId").takeIf { it.isNotBlank() && it != "null" })
            }
        }
        fun serializePlaces(places: List<SavedPlace>) = JSONArray().apply {
            places.forEach { place -> put(JSONObject().put("id", place.id).put("name", place.name)
                .put("aliases", JSONArray(place.aliases)).put("address", place.address)
                .put("latitude", place.latitude).put("longitude", place.longitude).put("isHome", place.isHome).put("clientId", place.clientId)) }
        }.toString()
        fun parseProfile(json: String): Profile {
            val data = JSONObject(json)
            return Profile(name = data.optString("name"), language = data.optString("language", "en").takeIf { it in listOf("en", "hi", "te") } ?: "en",
                completed = data.optBoolean("completed"), introSeen = data.optBoolean("introSeen"), tutorialSeen = data.optBoolean("tutorialSeen"),
                photoUrl = data.optString("photoUrl").takeIf { it.isNotBlank() && it != "null" })
        }
        fun serializeProfile(profile: Profile) = JSONObject().put("name", profile.name).put("language", profile.language)
            .put("completed", profile.completed).put("introSeen", profile.introSeen).put("tutorialSeen", profile.tutorialSeen)
            .put("photoUrl", profile.photoUrl).toString()
    }
}
