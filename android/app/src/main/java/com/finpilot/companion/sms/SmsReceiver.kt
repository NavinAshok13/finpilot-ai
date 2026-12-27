package com.finpilot.companion.sms

import android.Manifest
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.provider.Telephony
import androidx.core.content.ContextCompat
import androidx.work.Constraints
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import com.finpilot.companion.data.PendingSyncQueue
import com.finpilot.companion.data.SecurePreferences
import com.finpilot.companion.sync.TransactionSyncWorker

/**
 * Listens for incoming SMS ONLY when:
 * 1. User has explicitly enabled SMS detection inside FinPilot Companion.
 * 2. Runtime RECEIVE_SMS permission is actively granted by Android.
 * 3. User has an authenticated FinPilot session token.
 *
 * Raw SMS text is parsed in memory and discarded immediately.
 */
class SmsReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != Telephony.Sms.Intents.SMS_RECEIVED_ACTION) return

        val prefs = SecurePreferences(context)
        if (!prefs.smsDetectionEnabled || prefs.accessToken.isNullOrBlank()) return

        val hasPermission = ContextCompat.checkSelfPermission(
            context,
            Manifest.permission.RECEIVE_SMS
        ) == PackageManager.PERMISSION_GRANTED
        if (!hasPermission) {
            prefs.smsDetectionEnabled = false
            return
        }

        val messages = Telephony.Sms.Intents.getMessagesFromIntent(intent) ?: return
        val queue = PendingSyncQueue(context)
        var queuedAny = false

        // Group multipart messages by sender
        val grouped = messages.groupBy { it.displayOriginatingAddress ?: "UNKNOWN" }
        for ((sender, parts) in grouped) {
            val fullBody = parts.joinToString("") { it.displayMessageBody ?: "" }
            val parsed = BankSmsParser.parse(fullBody, sender) ?: continue
            queue.enqueue(parsed)
            queuedAny = true
        }

        if (queuedAny) {
            val work = OneTimeWorkRequestBuilder<TransactionSyncWorker>()
                .setConstraints(
                    Constraints.Builder()
                        .setRequiredNetworkType(NetworkType.CONNECTED)
                        .build()
                )
                .build()
            WorkManager.getInstance(context).enqueueUniqueWork(
                "finpilot_sms_sync",
                ExistingWorkPolicy.APPEND_OR_REPLACE,
                work
            )
        }
    }
}
