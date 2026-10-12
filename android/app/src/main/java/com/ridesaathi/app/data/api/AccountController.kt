package com.ridesaathi.app.data.api

import androidx.compose.runtime.*
import androidx.credentials.exceptions.GetCredentialCancellationException
import androidx.lifecycle.lifecycleScope
import com.google.firebase.auth.FirebaseAuthInvalidUserException
import com.ridesaathi.app.AppSession
import com.ridesaathi.app.BuildConfig
import com.ridesaathi.app.navigation.AppScreen
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import java.util.UUID
import java.util.concurrent.Executors

/** Serial account writes; recreation reconciles server state before further onboarding writes. */
internal class AccountController(private val app: AppSession) {
    private val worker = Executors.newSingleThreadExecutor()
    private var generation = 0
    val signedIn get() = app.identity.signedIn
    var busy by mutableStateOf(false)
        private set
    var restoringSession by mutableStateOf(false)
        private set
    var ready by mutableStateOf(false)
        private set
    var serverStep by mutableStateOf("profile")
        private set
    var needsRecovery by mutableStateOf(false)
        private set
    private var restoredUid: String? = app.identity.uid
    val api = com.ridesaathi.app.AppDependencies.accountApiFactory(BuildConfig.API_BASE_URL, { force ->
        if (app.identity.uid != restoredUid) throw ApiFailure(401, "UNAUTHENTICATED")
        try { app.identity.token(force) }
        catch (error: Exception) {
            if (error is FirebaseAuthInvalidUserException || error.cause is FirebaseAuthInvalidUserException)
                throw ApiFailure(401, "UNAUTHENTICATED")
            throw error
        }
    }, BuildConfig.DEBUG)

    fun connect(after: () -> Unit = {}) {
        if (busy) return
        if (ready && !needsRecovery) { after(); return }
        if (signedIn) { recover(after); return }
        busy = true
        app.activity.lifecycleScope.launch {
            try {
                app.identity.signIn()
                if (app.isDestroyed) return@launch
                val language = app.profile.language
                app.store.bindAccount(app.identity.uid)
                app.profile = app.store.profile().copy(language = language)
                app.places = app.store.places()
                restoredUid = app.identity.uid
                busy = false
                recover(after)
            } catch (error: CancellationException) {
                busy = false
                throw error
            } catch (_: GetCredentialCancellationException) {
                busy = false
                app.message = app.word("signInCancelled")
            } catch (error: Exception) {
                busy = false
                app.message = app.word(when {
                    error is ApiFailure && error.code == "NOT_CONFIGURED" -> "signInUnavailable"
                    error is ApiFailure && error.code == "NO_GOOGLE_ACCOUNT" -> "signInNoAccount"
                    else -> "signInRequired"
                })
            }
        }
    }

    fun resume() {
        if (!ready && !busy && signedIn) {
            restoringSession = app.profile.completed
            if (!app.profile.completed) app.onboarding.showAuthentication()
            recover()
        }
    }

    fun recover(after: () -> Unit = {}) {
        if (!signedIn || busy) return
        restoredUid = app.identity.uid
        val language = app.profile.language
        val owner = restoredUid ?: return
        val shouldImport = app.store.hasLegacyBackup() && app.store.claimLegacy(owner) && !app.store.legacyImported()
        val legacy = app.store.legacyProfile()
        val localPlaces = app.store.legacyPlaces()
        val snapshotId = app.store.legacySnapshot().getString("snapshot_id")
        run({
            var user = api.bootstrap(language)
            if (shouldImport) {
                val batches = localPlaces.chunked(100).ifEmpty { listOf(emptyList()) }
                batches.forEachIndexed { index, batch ->
                    val batchId = UUID.nameUUIDFromBytes("$snapshotId:$index".toByteArray()).toString()
                    api.importLegacy(legacyImport(batchId, legacy, batch))
                }
                user = api.bootstrap(language)
            }
            val places = api.places()
            // Existing completed V0 profiles need no repeat introduction/name/Home setup.
            if (shouldImport && legacy.completed && user.name.isNotBlank() && places.any { it.isHome }) {
                api.step("completed")
                user = api.bootstrap(language)
            }
            user to places
        }) { (user, places) ->
            if (shouldImport) app.store.markLegacyImported()
            ready = true
            needsRecovery = false
            serverStep = user.step
            app.profile = app.profile.copy(name = user.name.ifBlank { if (user.step == "profile") app.profile.name else "" },
                language = user.language, completed = user.step == "completed", photoUrl = user.photoUrl)
            app.places = places
            if (app.screen == AppScreen.PlaceEditor && app.editor.state.editingId == null) {
                places.firstOrNull { it.clientId == app.editor.state.creationId }?.let { app.editor.state.editingId = it.id }
            }
            app.store.saveAccount(app.profile, places)
            app.speechOutput.updateLanguage()
            if (app.screen == AppScreen.Onboarding || user.step != "completed") app.onboarding.restore(user.step)
            if (shouldImport) app.message = app.word("legacyPreserved")
            after()
        }
    }

    fun move(target: String, name: String? = null) {
        if (busy) return
        if (!ready || needsRecovery) { connect(); return }
        run({
            if (name != null) api.profile(name.trim())
            api.step(target)
            target
        }) {
            serverStep = it
            app.profile = app.profile.copy(completed = it == "completed")
            app.store.saveProfile(app.profile)
            app.onboarding.restore(it)
        }
    }

    fun language(code: String) {
        if (!ready) {
            if (signedIn) { connect { language(code) }; return }
            app.profile = app.profile.copy(language = code)
            app.store.saveProfile(app.profile)
            app.speechOutput.updateLanguage()
        } else run({ api.preferences(code) }) { user ->
            app.profile = app.profile.copy(language = user.language)
            app.store.saveProfile(app.profile)
            app.speechOutput.updateLanguage()
        }
    }

    fun <T> run(action: () -> T, success: (T) -> Unit) {
        if (busy) return
        busy = true
        app.message = ""
        val version = generation
        worker.execute {
            val result = runCatching(action)
            app.runOnUiThread {
                if (app.isDestroyed || version != generation) return@runOnUiThread
                busy = false
                restoringSession = false
                result.onSuccess(success).onFailure { error ->
                    if (error is ApiFailure && error.status == 401) {
                        logout(clearCredential = false)
                        app.message = app.word("signInRequired")
                    } else {
                        // A timeout may mean the mutation committed. Read state before another write.
                        needsRecovery = true
                        app.message = app.word(if (!ready) "accountRetry" else "apiRetry")
                    }
                }
            }
        }
    }

    fun logout(clearCredential: Boolean = true) {
        generation++
        busy = false
        ready = false
        needsRecovery = false
        restoredUid = null
        app.voice.stopListening()
        app.stopPrompt()
        app.destination.cancelDestinationSearch()
        app.shared.cancelSharedLocation()
        app.editor.cancelAddressSearch()
        app.ride.cancelRide()
        app.identity.signOut()
        app.store.bindAccount(null)
        val language = app.profile.language
        app.profile = app.store.profile().copy(name = "", language = language, completed = false, photoUrl = null, introSeen = true)
        app.places = emptyList()
        app.store.saveAccount(app.profile, app.places)
        app.onboarding.showAuthentication()
        if (clearCredential) app.activity.lifecycleScope.launch { runCatching { app.identity.clearCredentialState() } }
    }

    fun close() { generation++; worker.shutdownNow() }
}
