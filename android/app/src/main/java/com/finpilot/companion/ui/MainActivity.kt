package com.finpilot.companion.ui

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.lifecycle.lifecycleScope
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import com.finpilot.companion.R
import com.finpilot.companion.data.ApiClient
import com.finpilot.companion.data.DeviceRegisterRequest
import com.finpilot.companion.data.DeviceRevokeRequest
import com.finpilot.companion.data.LoginRequest
import com.finpilot.companion.data.PendingSyncQueue
import com.finpilot.companion.data.SecurePreferences
import com.finpilot.companion.sync.TransactionSyncWorker
import kotlinx.coroutines.launch

/**
 * Minimal, focused Android companion UI:
 * - FinPilot login
 * - Explicit SMS privacy disclosure & permission onboarding
 * - Enable / disable SMS detection & revoke device
 * - Manual sync trigger, queue count, sync status & error display
 */
class MainActivity : AppCompatActivity() {
    private lateinit var prefs: SecurePreferences
    private lateinit var queue: PendingSyncQueue
    private lateinit var statusText: TextView

    private val requestSmsPermission = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        if (granted) {
            enableSmsAfterPermission()
        } else {
            prefs.smsDetectionEnabled = false
            Toast.makeText(this, "SMS permission denied. Manual & CSV tracking still work.", Toast.LENGTH_LONG).show()
            updateStatus()
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        prefs = SecurePreferences(this)
        queue = PendingSyncQueue(this)

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(48, 48, 48, 48)
        }

        val title = TextView(this).apply {
            text = "FinPilot AI Companion"
            textSize = 22f
        }
        val subtitle = TextView(this).apply {
            text = "Optional bank transaction SMS sync (OTPs & personal SMS ignored)"
            textSize = 13f
        }
        val apiInput = EditText(this).apply {
            hint = "Backend API URL (https://.../api/)"
            setText(prefs.apiBaseUrl)
        }
        val emailInput = EditText(this).apply { hint = "FinPilot Email" }
        val passwordInput = EditText(this).apply {
            hint = "Password"
            inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD
        }
        statusText = TextView(this).apply {
            textSize = 13f
            setPadding(0, 24, 0, 24)
        }

        val loginBtn = Button(this).apply {
            text = "Sign In"
            setOnClickListener {
                prefs.apiBaseUrl = apiInput.text.toString().trim()
                lifecycleScope.launch {
                    try {
                        val api = ApiClient.create(prefs.apiBaseUrl) { null }
                        val res = api.login(LoginRequest(emailInput.text.toString().trim(), passwordInput.text.toString()))
                        prefs.accessToken = res.accessToken
                        prefs.refreshToken = res.refreshToken
                        prefs.lastError = null
                        Toast.makeText(this@MainActivity, "Signed in as ${res.user.fullName}", Toast.LENGTH_SHORT).show()
                    } catch (e: Exception) {
                        prefs.lastError = e.message
                        Toast.makeText(this@MainActivity, "Login failed: ${e.message}", Toast.LENGTH_LONG).show()
                    }
                    updateStatus()
                }
            }
        }

        val enableSmsBtn = Button(this).apply {
            text = "Enable Optional SMS Detection"
            setOnClickListener {
                if (prefs.accessToken.isNullOrBlank()) {
                    Toast.makeText(this@MainActivity, "Please sign in first.", Toast.LENGTH_SHORT).show()
                    return@setOnClickListener
                }
                AlertDialog.Builder(this@MainActivity)
                    .setTitle("SMS Transaction Detection Privacy")
                    .setMessage(getString(R.string.sms_disclosure))
                    .setPositiveButton("I Agree & Continue") { _, _ ->
                        val granted = ContextCompat.checkSelfPermission(
                            this@MainActivity,
                            Manifest.permission.RECEIVE_SMS
                        ) == PackageManager.PERMISSION_GRANTED
                        if (granted) enableSmsAfterPermission()
                        else requestSmsPermission.launch(Manifest.permission.RECEIVE_SMS)
                    }
                    .setNegativeButton("Cancel", null)
                    .show()
            }
        }

        val disableBtn = Button(this).apply {
            text = "Disable SMS & Revoke Device"
            setOnClickListener {
                prefs.smsDetectionEnabled = false
                queue.clear()
                lifecycleScope.launch {
                    try {
                        prefs.accessToken?.let { token ->
                            val api = ApiClient.create(prefs.apiBaseUrl) { token }
                            api.revokeDevice(DeviceRevokeRequest(prefs.deviceIdentifier))
                        }
                        Toast.makeText(this@MainActivity, "SMS detection disabled & device revoked.", Toast.LENGTH_SHORT).show()
                    } catch (e: Exception) {
                        prefs.lastError = e.message
                    }
                    updateStatus()
                }
            }
        }

        val syncNowBtn = Button(this).apply {
            text = "Sync Now"
            setOnClickListener {
                WorkManager.getInstance(this@MainActivity)
                    .enqueue(OneTimeWorkRequestBuilder<TransactionSyncWorker>().build())
                Toast.makeText(this@MainActivity, "Sync scheduled.", Toast.LENGTH_SHORT).show()
                updateStatus()
            }
        }

        listOf(title, subtitle, apiInput, emailInput, passwordInput, loginBtn, enableSmsBtn, syncNowBtn, disableBtn, statusText)
            .forEach { root.addView(it) }

        setContentView(ScrollView(this).apply { addView(root) })
        updateStatus()
    }

    private fun enableSmsAfterPermission() {
        prefs.smsDetectionEnabled = true
        lifecycleScope.launch {
            try {
                val api = ApiClient.create(prefs.apiBaseUrl) { prefs.accessToken }
                api.registerDevice(
                    DeviceRegisterRequest(
                        deviceName = "${Build.MANUFACTURER} ${Build.MODEL}",
                        deviceIdentifier = prefs.deviceIdentifier,
                        smsPermissionGranted = true
                    )
                )
                prefs.lastError = null
            } catch (e: Exception) {
                prefs.lastError = e.message
            }
            updateStatus()
        }
    }

    private fun updateStatus() {
        val signedIn = !prefs.accessToken.isNullOrBlank()
        val smsState = if (prefs.smsDetectionEnabled) "ENABLED" else "DISABLED (default)"
        val pendingCount = queue.getAll().size
        val err = prefs.lastError?.let { "\nLast error: $it" } ?: ""
        statusText.text =
            "Session: ${if (signedIn) "Authenticated" else "Signed out"}\n" +
                "SMS Detection: $smsState\n" +
                "Pending Queue: $pendingCount item(s)\n" +
                "Last Sync: ${prefs.lastSyncStatus}$err"
    }
}
