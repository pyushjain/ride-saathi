package com.ridesaathi.app.data.sync

import android.content.Context
import com.ridesaathi.app.data.local.LocalStore
import java.io.IOException
import java.security.MessageDigest
import java.security.SecureRandom

/** Private app storage, excluded from backup by the manifest. Secrets are scoped to the API URL. */
internal class InstallationStore(context: Context, private val local: LocalStore, baseUrl: String) : ProfileSyncStore {
    private val namespace = MessageDigest.getInstance("SHA-256")
        .digest(baseUrl.trim().trimEnd('/').toByteArray()).joinToString("") { "%02x".format(it) }
    private val prefs = context.applicationContext.getSharedPreferences("ride_saathi_sync_$namespace", Context.MODE_PRIVATE)

    override fun snapshot() = local.syncSnapshot()
    override fun acknowledgedRevision() = prefs.getLong("acknowledged_revision", 0)

    override fun token(): String = synchronized(lock) {
        prefs.getString("token", null) ?: ByteArray(32).also { SecureRandom().nextBytes(it) }
            .joinToString("") { "%02x".format(it) }.also {
                // Persist before registration so process death cannot orphan the identity.
                if (!prefs.edit().putString("token", it).commit()) throw IOException("Sync unavailable")
            }
    }

    override fun acknowledge(revision: Long) = synchronized(lock) {
        if (revision > acknowledgedRevision() &&
            !prefs.edit().putLong("acknowledged_revision", revision).commit()) {
            throw IOException("Sync unavailable")
        }
    }

    companion object { private val lock = Any() }
}
