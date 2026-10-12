package com.ridesaathi.app

import android.content.Context
import androidx.activity.ComponentActivity
import com.ridesaathi.app.data.api.*
import com.ridesaathi.app.data.local.LocalStore
import com.ridesaathi.app.domain.model.*
import org.json.JSONObject
import java.util.UUID

/** Isolated account fixtures installed by the instrumentation runner, never shipped in the APK. */
internal object QaAccounts {
    private const val uid = "isolated-qa-user"
    fun install() {
        AppDependencies.identityFactory = { activity -> FakeIdentity(activity) }
        AppDependencies.accountApiFactory = { _, _, _ -> FakeApi(androidx.test.platform.app.InstrumentationRegistry.getInstrumentation().targetContext) }
    }
    private class FakeIdentity(context: Context) : AccountIdentity {
        private val prefs = context.getSharedPreferences("ride_saathi", Context.MODE_PRIVATE)
        private val store = LocalStore(context)
        init {
            if (store.profile().completed && !prefs.contains("qa_auth")) {
                val profile = store.profile()
                val places = store.places()
                store.bindAccount(QaAccounts.uid)
                store.saveAccount(profile, places)
                prefs.edit().putBoolean("qa_auth", true).commit()
            }
        }
        override val uid get() = if (prefs.getBoolean("qa_auth", false)) QaAccounts.uid else null
        override suspend fun signIn() { prefs.edit().putBoolean("qa_auth", true).commit() }
        override fun token(forceRefresh: Boolean) = "isolated-fixture"
        override fun signOut() { prefs.edit().putBoolean("qa_auth", false).commit() }
        override suspend fun clearCredentialState() {}
    }
    private class FakeApi(context: Context) : AccountApi {
        private val prefs = context.getSharedPreferences("ride_saathi", Context.MODE_PRIVATE)
        private val seed = LocalStore(context)
        init {
            if (!prefs.contains("qa_server_profile")) {
                val guest = seed.profile()
                if (guest.completed) seed.bindAccount(uid)
                val profile = seed.profile()
                val places = seed.places()
                prefs.edit().putString("qa_server_profile", LocalStore.serializeProfile(profile))
                    .putString("qa_server_places", LocalStore.serializePlaces(places))
                    .putString("qa_server_step", if (profile.completed) "completed" else "profile").commit()
            }
        }
        private fun profile() = LocalStore.parseProfile(prefs.getString("qa_server_profile", "{}")!!)
        private fun user() = profile().let { ServerUser(uid, it.name, it.language, prefs.getString("qa_server_step", "profile")!!) }
        override fun bootstrap(language: String) = user()
        override fun profile(name: String): ServerUser {
            prefs.edit().putString("qa_server_profile", LocalStore.serializeProfile(profile().copy(name = name))).commit()
            return user()
        }
        override fun preferences(language: String): ServerUser {
            prefs.edit().putString("qa_server_profile", LocalStore.serializeProfile(profile().copy(language = language))).commit()
            return user()
        }
        override fun step(step: String) {
            check(step == "profile" || profile().name.isNotBlank())
            check(step !in listOf("saved_places", "completed") || places().any { it.isHome })
            prefs.edit().putString("qa_server_step", step)
                .putString("qa_server_profile", LocalStore.serializeProfile(profile().copy(completed = step == "completed"))).commit()
        }
        override fun places() = LocalStore.parsePlaces(prefs.getString("qa_server_places", "[]")!!)
        private fun persist(rows: List<SavedPlace>) { prefs.edit().putString("qa_server_places", LocalStore.serializePlaces(rows)).commit() }
        override fun save(point: PlaceCandidate, label: String, home: Boolean, id: String?, clientId: String, aliases: List<String>): SavedPlace {
            val rows = places()
            val old = rows.firstOrNull { if (home) it.isHome else it.id == id || it.clientId == clientId }
            val saved = SavedPlace(old?.id ?: UUID.randomUUID().toString(), if (home) "Home" else label, aliases, point.address, point.latitude, point.longitude, home, clientId)
            persist(rows.filterNot { it.id == saved.id || (home && it.isHome) } + saved)
            return saved
        }
        override fun delete(id: String) { persist(places().filterNot { it.id == id }) }
        override fun importLegacy(snapshot: JSONObject) = JSONObject().put("imported", 0)
    }
}
