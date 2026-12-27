package com.finpilot.companion.sync

import android.content.Context
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import com.finpilot.companion.data.ApiClient
import com.finpilot.companion.data.MobileSmsSyncRequest
import com.finpilot.companion.data.PendingSyncQueue
import com.finpilot.companion.data.SecurePreferences
import java.time.Instant

class TransactionSyncWorker(
    appContext: Context,
    params: WorkerParameters
) : CoroutineWorker(appContext, params) {

    override suspend fun doWork(): Result {
        val prefs = SecurePreferences(applicationContext)
        val token = prefs.accessToken ?: return Result.failure()
        val queue = PendingSyncQueue(applicationContext)
        val pending = queue.getAll()
        if (pending.isEmpty()) {
            prefs.lastSyncStatus = "Up to date (${Instant.now()})"
            return Result.success()
        }

        return try {
            val api = ApiClient.create(prefs.apiBaseUrl) { token }
            val response = api.syncTransactions(
                MobileSmsSyncRequest(
                    deviceIdentifier = prefs.deviceIdentifier,
                    transactions = pending
                )
            )
            queue.removeByKeys(pending.map { it.idempotencyKey }.toSet())
            prefs.lastSyncStatus =
                "Synced: ${response.synced}, Duplicates: ${response.duplicates}, Review: ${response.queuedForReview} at ${Instant.now()}"
            prefs.lastError = if (response.failed > 0) "${response.failed} item(s) failed" else null
            Result.success()
        } catch (e: Exception) {
            prefs.lastError = e.message ?: "Sync failed"
            Result.retry()
        }
    }
}
