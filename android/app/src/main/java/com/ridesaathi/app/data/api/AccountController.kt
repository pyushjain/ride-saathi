package com.ridesaathi.app.data.api

import androidx.credentials.CredentialManager
import androidx.credentials.exceptions.GetCredentialCancellationException
import kotlinx.coroutines.CancellationException
import androidx.credentials.GetCredentialRequest
import androidx.lifecycle.lifecycleScope
import com.google.android.libraries.identity.googleid.GetGoogleIdOption
import com.google.android.libraries.identity.googleid.GoogleIdTokenCredential
import kotlinx.coroutines.launch
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.google.android.gms.tasks.Tasks
import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.auth.GoogleAuthProvider
import com.ridesaathi.app.AppSession
import com.ridesaathi.app.BuildConfig
import com.ridesaathi.app.domain.model.PlaceCandidate
import com.ridesaathi.app.navigation.AppScreen
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

/** Foreground-only serialized writes. A failed step is reconciled before another navigation. */
internal class AccountController(private val app: AppSession) {
    private val worker = Executors.newSingleThreadExecutor()
    private val firebase by lazy { FirebaseAuth.getInstance() }
    val signedIn: Boolean get() = firebase.currentUser != null
    var busy by mutableStateOf(false)
        private set
    var restoringSession by mutableStateOf(false)
        private set
    var ready by mutableStateOf(false)
        private set
    var serverStep by mutableStateOf("profile")
        private set
    var needsRecovery = false
        private set
    private var savedName: String? = null
    val api = OnboardingApi(BuildConfig.API_BASE_URL, {
        val user = firebase.currentUser ?: throw ApiFailure(401, "UNAUTHENTICATED")
        Tasks.await(user.getIdToken(false), 15, TimeUnit.SECONDS).token ?: throw ApiFailure(401, "UNAUTHENTICATED")
    }, BuildConfig.DEBUG)
    fun connect(after: () -> Unit = {}) {
        if (busy) return
        if (ready && !needsRecovery) { after(); return }
        if (firebase.currentUser != null) { recover(after); return }
        val resource = app.activity.resources.getIdentifier("default_web_client_id", "string", app.activity.packageName)
        if (resource == 0) { app.message = app.word("signInUnavailable"); return }
        val option = GetGoogleIdOption.Builder().setServerClientId(app.activity.getString(resource))
            .setFilterByAuthorizedAccounts(false).build()
        busy = true
        app.activity.lifecycleScope.launch {
            try {
                val response = CredentialManager.create(app.activity).getCredential(app.activity,
                    GetCredentialRequest.Builder().addCredentialOption(option).build())
                val credential = GoogleIdTokenCredential.createFrom(response.credential.data)
                firebase.signInWithCredential(GoogleAuthProvider.getCredential(credential.idToken, null)).addOnCompleteListener {
                    if (app.isDestroyed) return@addOnCompleteListener
                    busy = false
                    if (it.isSuccessful) recover(after) else app.message = app.word("signInRequired")
                }
            } catch (error: CancellationException) {
                busy = false
                throw error
            } catch (_: GetCredentialCancellationException) {
                busy = false
                app.message = app.word("signInCancelled")
            } catch (_: Exception) {
                busy = false
                app.message = app.word("signInRequired")
            }
        }
    }

    fun resume() {
        if (!ready && !busy && firebase.currentUser != null) {
            restoringSession = app.profile.completed
            if (!app.profile.completed) app.onboarding.showAuthentication()
            recover()
        }
    }

    fun recover(after: () -> Unit = {}) {
        run({ api.bootstrap(app.profile.language) to api.places() }) { (user, places) ->
            ready = true
            needsRecovery = false
            savedName = user.name
            serverStep = user.step
            app.profile = app.profile.copy(name = user.name, language = user.language,
                completed = user.step == "completed", photoUrl = user.photoUrl)
            app.store.saveProfile(app.profile)
            app.places = places
            app.store.savePlaces(places)
            app.speechOutput.updateLanguage()
            // A completed account may already be showing a shared destination or another screen.
            if (app.screen == AppScreen.Onboarding || user.step != "completed") app.onboarding.restore(user.step)
            after()
        }
    }

    fun move(target: String, name: String? = null) {
        if (busy) return
        // Reconcile ambiguous writes; never replay a stale transition automatically.
        if (needsRecovery || !ready) { connect(); return }
        run({
            if (name != null && savedName != name.trim()) {
                val user = api.profile(name)
                savedName = user.name
            }
            try { api.step(target) } catch (error: Exception) { needsRecovery = true; throw error }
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
            app.profile = app.profile.copy(language = code)
            app.store.saveProfile(app.profile)
            app.speechOutput.updateLanguage()
        } else run({ api.preferences(code) }) { user ->
            app.profile = app.profile.copy(language = user.language)
            app.store.saveProfile(app.profile)
            app.speechOutput.updateLanguage()
        }
    }

    fun resolve(candidate: PlaceCandidate, after: (PlaceCandidate) -> Unit) {
        val valid = candidate.latitude.isFinite() && candidate.longitude.isFinite() &&
            candidate.latitude in -90.0..90.0 && candidate.longitude in -180.0..180.0 &&
            !candidate.address.isBlank()
        if (valid) after(candidate) else app.message = app.word("searchNoResults")
    }

    fun <T> run(action: () -> T, create: Boolean = false, success: (T) -> Unit) {
        if (busy) return
        busy = true
        app.message = ""
        worker.execute {
            val result = runCatching(action)
            val error = result.exceptionOrNull()
            val ambiguousCreate = create && error != null && !(error is ApiFailure && error.status in 400..499)
            val refreshed = if (ambiguousCreate) runCatching { api.places() }.getOrNull() else null
            app.runOnUiThread {
                if (app.isDestroyed) return@runOnUiThread
                busy = false
                restoringSession = false
                result.onSuccess(success).onFailure { error ->
                    if (error is ApiFailure && error.code == "USER_NOT_FOUND") {
                        ready = false; needsRecovery = true
                        recover()
                        return@onFailure
                    }
                    if (error is ApiFailure && error.status == 401) {
                        ready = false
                        firebase.signOut()
                        app.voice.endSession()
                        app.onboarding.showAuthentication()
                        app.message = app.word("signInRequired")
                        return@onFailure
                    }
                    if (ambiguousCreate) {
                        if (refreshed != null) { app.places = refreshed; app.store.savePlaces(refreshed) }
                        else { ready = false; needsRecovery = true }
                        app.screen = app.editor.returnScreen
                    }
                    app.message = app.word(if (ambiguousCreate) "createUnknown" else if (error is ApiFailure && error.status == 401) "signInRequired" else if (!ready) "accountRetry" else "apiRetry")
                }
            }
        }
    }

    fun close() { worker.shutdownNow() }
}
