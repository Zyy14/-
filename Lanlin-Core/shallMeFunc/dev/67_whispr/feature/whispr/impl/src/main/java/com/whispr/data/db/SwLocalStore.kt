package com.whispr.data.db

import android.content.Context
import android.os.Looper
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.asCoroutineDispatcher
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.Executors

private val Context.whisprLocalStore by preferencesDataStore(name = "whispr_local")

class SwLocalStore(context: Context) {
    private val dataStore = context.applicationContext.whisprLocalStore
    private val gate = Any()
    private val writer = CoroutineScope(
        SupervisorJob() + Executors.newSingleThreadExecutor().asCoroutineDispatcher(),
    )
    private val signals = Channel<Unit>(Channel.CONFLATED)

    @Volatile private var hydrated = false
    @Volatile private var memory = SwLocalMemory()

    init {
        writer.launch {
            for (ignored in signals) {
                var snap = synchronized(gate) { memory }
                while (true) {
                    dataStore.edit { prefs ->
                        prefs[KEY_BLOB] = snap.encode()
                    }
                    val latest = synchronized(gate) { memory }
                    if (latest == snap) break
                    snap = latest
                }
            }
        }
    }

    suspend fun swFuncHydrate() {
        if (hydrated) return
        val prefs = dataStore.data.first()
        synchronized(gate) {
            if (hydrated) return
            memory = SwLocalMemory.decode(prefs[KEY_BLOB].orEmpty())
            hydrated = true
        }
    }

    fun swFuncFavoriteIds(): Set<String> {
        swFuncEnsure()
        return memory.favorites
    }

    fun swFuncToggleFavorite(userId: String) {
        swFuncEnsure()
        synchronized(gate) {
            val next = memory.favorites.toMutableSet()
            if (!next.add(userId)) next.remove(userId)
            memory = memory.copy(favorites = next)
            hydrated = true
        }
        signals.trySend(Unit)
    }

    fun swFuncPref(key: String): String? {
        swFuncEnsure()
        return memory.prefs[key]
    }

    fun swFuncPutPref(key: String, value: String) {
        swFuncEnsure()
        synchronized(gate) {
            memory = memory.copy(prefs = memory.prefs + (key to value))
            hydrated = true
        }
        signals.trySend(Unit)
    }

    fun swFuncThreads(): List<SwThreadRow> {
        swFuncEnsure()
        return memory.threads
    }

    fun swFuncSaveThread(userId: String, relationId: String, nickname: String, avatar: String, lastMessage: String) {
        swFuncEnsure()
        synchronized(gate) {
            val existing = memory.threads.firstOrNull { it.swVarUserId == userId }
            val row = SwThreadRow(
                swVarUserId = userId,
                swVarRelationId = relationId.ifBlank { existing?.swVarRelationId.orEmpty() },
                swVarNickname = nickname.ifBlank { existing?.swVarNickname.orEmpty() },
                swVarAvatar = avatar.ifBlank { existing?.swVarAvatar.orEmpty() },
                swVarLastMessage = lastMessage.ifBlank { existing?.swVarLastMessage.orEmpty() },
                swVarUpdatedAt = System.currentTimeMillis(),
            )
            val rest = memory.threads.filterNot { it.swVarUserId == userId || it.swVarRelationId == row.swVarRelationId }
            memory = memory.copy(threads = listOf(row) + rest)
            hydrated = true
        }
        signals.trySend(Unit)
    }

    fun swFuncDeleteThread(relationId: String, userId: String) {
        swFuncEnsure()
        synchronized(gate) {
            memory = memory.copy(
                threads = memory.threads.filterNot {
                    it.swVarUserId == userId || (relationId.isNotBlank() && it.swVarRelationId == relationId)
                },
                messages = if (relationId.isBlank()) memory.messages else memory.messages.filterNot { it.swVarRelationId == relationId },
            )
            hydrated = true
        }
        signals.trySend(Unit)
    }

    fun swFuncBlocked(): List<com.whispr.domain.social.SwBlockedPerson> {
        val raw = swFuncPref("blocked").orEmpty()
        val array = runCatching { org.json.JSONArray(raw) }.getOrNull() ?: return emptyList()
        return buildList {
            for (index in 0 until array.length()) {
                val row = array.optJSONObject(index) ?: continue
                add(
                    com.whispr.domain.social.SwBlockedPerson(
                        swVarUserId = row.optString("userId"),
                        swVarNickname = row.optString("nickname"),
                        swVarAvatar = row.optString("avatar"),
                        swVarRelationId = row.optString("relationId"),
                    ),
                )
            }
        }
    }

    fun swFuncRememberBlocked(userId: String, nickname: String, avatar: String, relationId: String) {
        if (userId.isBlank()) return
        val next = swFuncBlocked().filterNot { it.swVarUserId == userId }
        val saved = listOf(com.whispr.domain.social.SwBlockedPerson(userId, nickname, avatar, relationId)) + next
        val array = org.json.JSONArray()
        saved.forEach { person ->
            array.put(
                org.json.JSONObject()
                    .put("userId", person.swVarUserId)
                    .put("nickname", person.swVarNickname)
                    .put("avatar", person.swVarAvatar)
                    .put("relationId", person.swVarRelationId),
            )
        }
        swFuncPutPref("blocked", array.toString())
    }

    fun swFuncMessages(relationId: String): List<SwChatLine> {
        swFuncEnsure()
        return memory.messages.filter { it.swVarRelationId == relationId }
    }

    fun swFuncSaveMessage(relationId: String, mine: Boolean, body: String) {
        swFuncEnsure()
        synchronized(gate) {
            val line = SwChatLine(
                swVarId = java.util.UUID.randomUUID().toString(),
                swVarRelationId = relationId,
                swVarMine = mine,
                swVarBody = body,
                swVarCreatedAt = System.currentTimeMillis(),
            )
            memory = memory.copy(messages = memory.messages + line)
            hydrated = true
        }
        signals.trySend(Unit)
    }

    private fun swFuncEnsure() {
        if (hydrated) return
        if (Looper.myLooper() == Looper.getMainLooper()) return
        runBlocking { swFuncHydrate() }
    }

    private companion object {
        val KEY_BLOB = stringPreferencesKey("blob")
    }
}

private data class SwLocalMemory(
    val favorites: Set<String> = emptySet(),
    val prefs: Map<String, String> = emptyMap(),
    val threads: List<SwThreadRow> = emptyList(),
    val messages: List<SwChatLine> = emptyList(),
) {
    fun encode(): String {
        val root = JSONObject()
        root.put("favorites", JSONArray(favorites.toList()))
        root.put("prefs", JSONObject(prefs))
        root.put("threads", JSONArray().apply {
            threads.forEach { row ->
                put(JSONObject()
                    .put("userId", row.swVarUserId)
                    .put("relationId", row.swVarRelationId)
                    .put("nickname", row.swVarNickname)
                    .put("avatar", row.swVarAvatar)
                    .put("lastMessage", row.swVarLastMessage)
                    .put("updatedAt", row.swVarUpdatedAt))
            }
        })
        root.put("messages", JSONArray().apply {
            messages.forEach { line ->
                put(JSONObject()
                    .put("id", line.swVarId)
                    .put("relationId", line.swVarRelationId)
                    .put("mine", line.swVarMine)
                    .put("body", line.swVarBody)
                    .put("createdAt", line.swVarCreatedAt))
            }
        })
        return root.toString()
    }

    companion object {
        fun decode(raw: String): SwLocalMemory {
            if (raw.isBlank()) return SwLocalMemory()
            val root = runCatching { JSONObject(raw) }.getOrNull() ?: return SwLocalMemory()
            val favorites = buildSet {
                val array = root.optJSONArray("favorites") ?: JSONArray()
                for (index in 0 until array.length()) add(array.optString(index))
            }
            val prefs = buildMap {
                val obj = root.optJSONObject("prefs") ?: JSONObject()
                obj.keys().forEach { key -> put(key, obj.optString(key)) }
            }
            val threads = buildList {
                val array = root.optJSONArray("threads") ?: JSONArray()
                for (index in 0 until array.length()) {
                    val row = array.optJSONObject(index) ?: continue
                    add(SwThreadRow(
                        swVarUserId = row.optString("userId"),
                        swVarRelationId = row.optString("relationId"),
                        swVarNickname = row.optString("nickname"),
                        swVarAvatar = row.optString("avatar"),
                        swVarLastMessage = row.optString("lastMessage"),
                        swVarUpdatedAt = row.optLong("updatedAt"),
                    ))
                }
            }
            val messages = buildList {
                val array = root.optJSONArray("messages") ?: JSONArray()
                for (index in 0 until array.length()) {
                    val row = array.optJSONObject(index) ?: continue
                    add(SwChatLine(
                        swVarId = row.optString("id"),
                        swVarRelationId = row.optString("relationId"),
                        swVarMine = row.optBoolean("mine"),
                        swVarBody = row.optString("body"),
                        swVarCreatedAt = row.optLong("createdAt"),
                    ))
                }
            }
            return SwLocalMemory(favorites, prefs, threads, messages)
        }
    }
}

data class SwThreadRow(
    val swVarUserId: String,
    val swVarRelationId: String,
    val swVarNickname: String,
    val swVarAvatar: String,
    val swVarLastMessage: String,
    val swVarUpdatedAt: Long,
)

data class SwChatLine(
    val swVarId: String,
    val swVarRelationId: String,
    val swVarMine: Boolean,
    val swVarBody: String,
    val swVarCreatedAt: Long,
)
