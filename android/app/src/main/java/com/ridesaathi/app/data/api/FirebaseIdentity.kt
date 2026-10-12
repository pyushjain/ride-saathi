package com.ridesaathi.app.data.api

import androidx.activity.ComponentActivity
import androidx.credentials.CredentialManager
import androidx.credentials.ClearCredentialStateRequest
import androidx.credentials.CustomCredential
import androidx.credentials.GetCredentialRequest
import androidx.credentials.exceptions.NoCredentialException
import com.google.android.libraries.identity.googleid.GetGoogleIdOption
import com.google.android.libraries.identity.googleid.GoogleIdTokenCredential
import com.google.android.gms.tasks.Tasks
import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.auth.GoogleAuthProvider
import kotlinx.coroutines.suspendCancellableCoroutine
import java.util.concurrent.TimeUnit
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

internal interface AccountIdentity {
    val uid: String?
    val signedIn: Boolean get() = uid != null
    suspend fun signIn()
    fun token(forceRefresh: Boolean): String
    fun signOut()
    suspend fun clearCredentialState()
}

/** Firebase owns refresh/session storage. ID tokens exist only while making a request. */
internal class FirebaseIdentity(private val activity: ComponentActivity) : AccountIdentity {
    private val firebase: FirebaseAuth? get() = runCatching { FirebaseAuth.getInstance() }.getOrNull()
    override val uid: String? get() = firebase?.currentUser?.uid
    override val signedIn: Boolean get() = uid != null

    override suspend fun signIn() {
        val auth = firebase ?: throw ApiFailure(0, "NOT_CONFIGURED")
        // Optional generated resource: absent client configuration must fail gracefully.
        @android.annotation.SuppressLint("DiscouragedApi")
        val resource = activity.resources.getIdentifier("default_web_client_id", "string", activity.packageName)
        if (resource == 0) throw ApiFailure(0, "NOT_CONFIGURED")
        val option = GetGoogleIdOption.Builder().setServerClientId(activity.getString(resource))
            .setFilterByAuthorizedAccounts(false).build()
        val response = try {
            CredentialManager.create(activity).getCredential(activity,
                GetCredentialRequest.Builder().addCredentialOption(option).build())
        } catch (_: NoCredentialException) {
            throw ApiFailure(401, "NO_GOOGLE_ACCOUNT")
        }
        val result = response.credential
        if (result !is CustomCredential || result.type != GoogleIdTokenCredential.TYPE_GOOGLE_ID_TOKEN_CREDENTIAL)
            throw ApiFailure(401, "UNAUTHENTICATED")
        val credential = GoogleIdTokenCredential.createFrom(result.data)
        suspendCancellableCoroutine<Unit> { continuation ->
            auth.signInWithCredential(GoogleAuthProvider.getCredential(credential.idToken, null))
                .addOnCompleteListener { task ->
                    if (continuation.isActive) {
                        if (task.isSuccessful) continuation.resume(Unit)
                        else continuation.resumeWithException(task.exception ?: ApiFailure(401, "UNAUTHENTICATED"))
                    }
                }
        }
    }

    /** Called on the account worker, never the UI thread. */
    override fun token(forceRefresh: Boolean): String {
        val user = firebase?.currentUser ?: throw ApiFailure(401, "UNAUTHENTICATED")
        return Tasks.await(user.getIdToken(forceRefresh), 15, TimeUnit.SECONDS).token
            ?: throw ApiFailure(401, "UNAUTHENTICATED")
    }

    override fun signOut() { firebase?.signOut() }
    override suspend fun clearCredentialState() {
        CredentialManager.create(activity).clearCredentialState(ClearCredentialStateRequest())
    }
}
