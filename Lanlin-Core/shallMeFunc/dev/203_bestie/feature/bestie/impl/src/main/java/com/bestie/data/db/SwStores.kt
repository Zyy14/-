package com.bestie.data.db

import android.content.Context
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

private val Context.sessionStore by preferencesDataStore(name = "bestie_session")
private val Context.localStore by preferencesDataStore(name = "bestie_local")

data class SwSavedSession(
    val swVarToken: String,
    val swVarImToken: String,
    val swVarUserId: Long,
    val swVarNickname: String,
    val swVarHeadPic: String = "",
)

class SwSessionStore(context: Context) {
    private val appContext = context.applicationContext
    private val store = appContext.sessionStore
    private val lock = Any()
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val opened = CompletableDeferred<Unit>()
    private val edits = Channel<(androidx.datastore.preferences.core.MutablePreferences) -> Unit>(Channel.UNLIMITED)
    private var session: SwSavedSession? = null
    private var device: String = ""
    private var hydrated = false

    init {
        scope.launch {
            val prefs = runCatching { store.data.first() }.getOrNull()
            synchronized(lock) {
                if (!hydrated) {
                    if (session == null && prefs != null) {
                        val token = prefs[SwKeys.token].orEmpty()
                        if (token.isNotEmpty()) {
                            session = SwSavedSession(
                                swVarToken = token,
                                swVarImToken = prefs[SwKeys.imToken].orEmpty(),
                                swVarUserId = prefs[SwKeys.userId]?.toLongOrNull() ?: 0L,
                                swVarNickname = prefs[SwKeys.nickname].orEmpty(),
                                swVarHeadPic = prefs[SwKeys.headPic].orEmpty(),
                            )
                        }
                    }
                    if (device.isEmpty() && prefs != null) device = prefs[SwKeys.device].orEmpty()
                    hydrated = true
                }
                if (!opened.isCompleted) opened.complete(Unit)
            }
            for (edit in edits) {
                store.edit { edit(it) }
            }
        }
    }

    suspend fun swFuncAwaitReady() {
        opened.await()
    }

    fun swFuncIsSignedIn(): Boolean = session?.swVarToken.orEmpty().isNotEmpty()

    fun swFuncToken(): String = session?.swVarToken.orEmpty()

    fun swFuncCurrent(): SwSavedSession? = session

    fun swFuncSave(token: String, imToken: String, userId: Long, nickname: String, headPic: String = "") {
        synchronized(lock) {
            session = SwSavedSession(token, imToken, userId, nickname, headPic)
        }
        swFuncEnqueue {
            it[SwKeys.token] = token
            it[SwKeys.imToken] = imToken
            it[SwKeys.userId] = userId.toString()
            it[SwKeys.nickname] = nickname
            it[SwKeys.headPic] = headPic
        }
    }

    fun swFuncSaveHeadPic(headPic: String) {
        if (headPic.isBlank()) return
        synchronized(lock) {
            val current = session ?: return
            session = current.copy(swVarHeadPic = headPic)
        }
        swFuncEnqueue { it[SwKeys.headPic] = headPic }
    }

    fun swFuncClear() {
        synchronized(lock) { session = null }
        swFuncEnqueue {
            it.remove(SwKeys.token)
            it.remove(SwKeys.imToken)
            it.remove(SwKeys.userId)
            it.remove(SwKeys.nickname)
            it[SwKeys.headPic] = ""
        }
    }

    fun swFuncDeviceId(): String {
        synchronized(lock) {
            if (device.isNotEmpty()) return device
        }
        val created = UUID.randomUUID().toString().replace("-", "")
        synchronized(lock) {
            if (device.isNotEmpty()) return device
            device = created
        }
        swFuncEnqueue { it[SwKeys.device] = created }
        return created
    }

    private fun swFuncEnqueue(edit: (androidx.datastore.preferences.core.MutablePreferences) -> Unit) {
        edits.trySend(edit)
    }

    private object SwKeys {
        val token = stringPreferencesKey("token")
        val imToken = stringPreferencesKey("im_token")
        val userId = stringPreferencesKey("user_id")
        val nickname = stringPreferencesKey("nickname")
        val headPic = stringPreferencesKey("head_pic")
        val device = stringPreferencesKey("device_id")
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
    val swVarMine: Boolean,
    val swVarBody: String,
    val swVarCreatedAt: Long,
)

class SwLocalStore(context: Context) {
    private val appContext = context.applicationContext
    private val store = appContext.localStore
    private val lock = Any()
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val opened = CompletableDeferred<Unit>()
    private val blobs = Channel<String>(Channel.UNLIMITED)
    private var favorites = linkedSetOf<String>()
    private val prefs = linkedMapOf<String, String>()
    private val threads = linkedMapOf<String, SwThreadRow>()
    private val messages = linkedMapOf<String, MutableList<SwChatLine>>()
    private var dirty = false

    init {
        scope.launch {
            val raw = runCatching { store.data.first()[SwKeys.blob].orEmpty() }.getOrDefault("")
            synchronized(lock) {
                if (!dirty && raw.isNotEmpty()) swFuncApply(raw)
                if (!opened.isCompleted) opened.complete(Unit)
            }
            for (encoded in blobs) {
                store.edit { it[SwKeys.blob] = encoded }
            }
        }
    }

    suspend fun swFuncAwaitReady() {
        opened.await()
    }

    fun swFuncFavoriteIds(): Set<String> = synchronized(lock) { favorites.toSet() }

    fun swFuncToggleFavorite(userId: String) {
        synchronized(lock) {
            dirty = true
            if (!favorites.add(userId)) favorites.remove(userId)
            swFuncPersist()
        }
    }

    fun swFuncPref(key: String): String? = synchronized(lock) { prefs[key] }

    fun swFuncPutPref(key: String, value: String) {
        synchronized(lock) {
            dirty = true
            prefs[key] = value
            swFuncPersist()
        }
    }

    fun swFuncThreads(): List<SwThreadRow> = synchronized(lock) { threads.values.sortedByDescending { it.swVarUpdatedAt } }

    fun swFuncSaveThread(userId: String, relationId: String, nickname: String, avatar: String, lastMessage: String) {
        synchronized(lock) {
            dirty = true
            val existing = threads[userId]
            threads[userId] = SwThreadRow(
            swVarUserId = userId,
            swVarRelationId = relationId.ifBlank { existing?.swVarRelationId.orEmpty() },
            swVarNickname = nickname.ifBlank { existing?.swVarNickname.orEmpty() },
            swVarAvatar = avatar.ifBlank { existing?.swVarAvatar.orEmpty() },
            swVarLastMessage = lastMessage.ifBlank { existing?.swVarLastMessage.orEmpty() },
            swVarUpdatedAt = System.currentTimeMillis(),
            )
            swFuncPersist()
        }
    }

    fun swFuncMessages(relationId: String): List<SwChatLine> = synchronized(lock) { messages[relationId].orEmpty().toList() }

    fun swFuncSaveMessage(relationId: String, mine: Boolean, body: String) {
        synchronized(lock) {
            dirty = true
            val rows = messages.getOrPut(relationId) { mutableListOf() }
            rows += SwChatLine(
                swVarId = UUID.randomUUID().toString(),
                swVarMine = mine,
                swVarBody = body,
                swVarCreatedAt = System.currentTimeMillis(),
            )
            swFuncPersist()
        }
    }

    private fun swFuncApply(raw: String) {
        val json = JSONObject(raw)
        json.optJSONArray("favorites")?.let { array ->
            for (index in 0 until array.length()) favorites += array.optString(index)
        }
        json.optJSONObject("prefs")?.let { objectPrefs ->
            objectPrefs.keys().forEach { key -> prefs[key] = objectPrefs.optString(key) }
        }
        json.optJSONArray("threads")?.let { array ->
            for (index in 0 until array.length()) {
                val row = array.optJSONObject(index) ?: continue
                val userId = row.optString("userId")
                threads[userId] = SwThreadRow(
                    swVarUserId = userId,
                    swVarRelationId = row.optString("relationId"),
                    swVarNickname = row.optString("nickname"),
                    swVarAvatar = row.optString("avatar"),
                    swVarLastMessage = row.optString("lastMessage"),
                    swVarUpdatedAt = row.optLong("updatedAt"),
                )
            }
        }
        json.optJSONObject("messages")?.let { objectMessages ->
            objectMessages.keys().forEach { relationId ->
                val array = objectMessages.optJSONArray(relationId) ?: return@forEach
                val rows = mutableListOf<SwChatLine>()
                for (index in 0 until array.length()) {
                    val row = array.optJSONObject(index) ?: continue
                    rows += SwChatLine(
                        swVarId = row.optString("id"),
                        swVarMine = row.optBoolean("mine"),
                        swVarBody = row.optString("body"),
                        swVarCreatedAt = row.optLong("createdAt"),
                    )
                }
                messages[relationId] = rows
            }
        }
    }

    private fun swFuncPersist() {
        val blob = JSONObject()
        blob.put("favorites", JSONArray().apply { favorites.forEach { put(it) } })
        blob.put("prefs", JSONObject(prefs as Map<*, *>))
        blob.put(
            "threads",
            JSONArray().apply {
                threads.values.forEach { row ->
                    put(
                        JSONObject()
                            .put("userId", row.swVarUserId)
                            .put("relationId", row.swVarRelationId)
                            .put("nickname", row.swVarNickname)
                            .put("avatar", row.swVarAvatar)
                            .put("lastMessage", row.swVarLastMessage)
                            .put("updatedAt", row.swVarUpdatedAt),
                    )
                }
            },
        )
        val messageObject = JSONObject()
        messages.forEach { (relationId, rows) ->
            messageObject.put(
                relationId,
                JSONArray().apply {
                    rows.forEach { line ->
                        put(
                            JSONObject()
                                .put("id", line.swVarId)
                                .put("mine", line.swVarMine)
                                .put("body", line.swVarBody)
                                .put("createdAt", line.swVarCreatedAt),
                        )
                    }
                },
            )
        }
        blob.put("messages", messageObject)
        val encoded = blob.toString()
        blobs.trySend(encoded)
    }

    private object SwKeys {
        val blob = stringPreferencesKey("blob")
    }
}
