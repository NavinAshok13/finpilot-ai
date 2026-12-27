package com.finpilot.companion.data

import android.content.Context
import com.google.gson.Gson
import com.google.gson.reflect.TypeToken

/**
 * Local temporary queue holding ONLY parsed structured transaction items awaiting HTTPS sync.
 * Items are cleared after confirmed backend sync. Raw SMS content is never stored.
 */
class PendingSyncQueue(context: Context) {
    private val prefs = context.getSharedPreferences("finpilot_pending_queue", Context.MODE_PRIVATE)
    private val gson = Gson()
    private val listType = object : TypeToken<MutableList<MobileSmsSyncItem>>() {}.type

    @Synchronized
    fun getAll(): List<MobileSmsSyncItem> {
        val raw = prefs.getString("items", "[]") ?: "[]"
        return gson.fromJson<MutableList<MobileSmsSyncItem>>(raw, listType) ?: mutableListOf()
    }

    @Synchronized
    fun enqueue(item: MobileSmsSyncItem) {
        val current = getAll().toMutableList()
        if (current.any { it.idempotencyKey == item.idempotencyKey }) return
        current.add(item)
        prefs.edit().putString("items", gson.toJson(current)).apply()
    }

    @Synchronized
    fun removeByKeys(keys: Set<String>) {
        val remaining = getAll().filterNot { it.idempotencyKey in keys }
        prefs.edit().putString("items", gson.toJson(remaining)).apply()
    }

    @Synchronized
    fun clear() {
        prefs.edit().remove("items").apply()
    }
}
