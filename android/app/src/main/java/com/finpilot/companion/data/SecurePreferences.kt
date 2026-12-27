package com.finpilot.companion.data

import android.content.Context
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey
import java.util.UUID

/**
 * Stores minimal auth tokens, device ID, and opt-in flag using Android Keystore encryption.
 * Raw SMS text is NEVER persisted here.
 */
class SecurePreferences(context: Context) {
    private val masterKey = MasterKey.Builder(context)
        .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
        .build()

    private val prefs = EncryptedSharedPreferences.create(
        context,
        "finpilot_secure_prefs",
        masterKey,
        EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
        EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM
    )

    var accessToken: String?
        get() = prefs.getString("access_token", null)
        set(value) = prefs.edit().putString("access_token", value).apply()

    var refreshToken: String?
        get() = prefs.getString("refresh_token", null)
        set(value) = prefs.edit().putString("refresh_token", value).apply()

    var apiBaseUrl: String
        get() = prefs.getString("api_base_url", null) ?: "https://api.example.com/api/"
        set(value) = prefs.edit().putString("api_base_url", value).apply()

    // Strictly disabled by default until user completes disclosure & grants OS permission
    var smsDetectionEnabled: Boolean
        get() = prefs.getBoolean("sms_detection_enabled", false)
        set(value) = prefs.edit().putBoolean("sms_detection_enabled", value).apply()

    var lastSyncStatus: String
        get() = prefs.getString("last_sync_status", "Never synced") ?: "Never synced"
        set(value) = prefs.edit().putString("last_sync_status", value).apply()

    var lastError: String?
        get() = prefs.getString("last_error", null)
        set(value) = prefs.edit().putString("last_error", value).apply()

    val deviceIdentifier: String
        get() {
            val existing = prefs.getString("device_identifier", null)
            if (existing != null) return existing
            val generated = "android-${UUID.randomUUID()}"
            prefs.edit().putString("device_identifier", generated).apply()
            return generated
        }

    fun clearSession() {
        prefs.edit()
            .remove("access_token")
            .remove("refresh_token")
            .putBoolean("sms_detection_enabled", false)
            .apply()
    }
}
