package com.whispr.data.db

import android.content.Context
import android.os.Looper
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.longPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.asCoroutineDispatcher
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import java.util.concurrent.Executors

private val Context.whisprSessionStore by preferencesDataStore(name = "whispr_session")

class SwSessionStore(context: Context) {
    private val dataStore = context.applicationContext.whisprSessionStore
    private val gate = Any()
    private val writer = CoroutineScope(
        SupervisorJob() + Executors.newSingleThreadExecutor().asCoroutineDispatcher(),
    )
    private val signals = Channel<Unit>(Channel.CONFLATED)

    @Volatile private var hydrated = false
    @Volatile private var session: SwSavedSession? = null
    @Volatile private var deviceId: String = ""

    init {
        writer.launch {
            for (ignored in signals) {
                var snap = synchronized(gate) { session to deviceId }
                while (true) {
                    dataStore.edit { prefs ->
                        val saved = snap.first
                        if (saved == null) {
                            prefs.remove(KEY_TOKEN)
                            prefs.remove(KEY_IM)
                            prefs.remove(KEY_USER)
                            prefs.remove(KEY_NAME)
                            prefs.remove(KEY_HEAD)
                        } else {
                            prefs[KEY_TOKEN] = saved.swVarToken
                            prefs[KEY_IM] = saved.swVarImToken
                            prefs[KEY_USER] = saved.swVarUserId
                            prefs[KEY_NAME] = saved.swVarNickname
                            prefs[KEY_HEAD] = saved.swVarHeadPic
                        }
                        if (snap.second.isNotEmpty()) prefs[KEY_DEVICE] = snap.second
                    }
                    val latest = synchronized(gate) { session to deviceId }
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
            val token = prefs[KEY_TOKEN].orEmpty()
            session = if (token.isEmpty()) {
                null
            } else {
                SwSavedSession(
                    swVarToken = token,
                    swVarImToken = prefs[KEY_IM].orEmpty(),
                    swVarUserId = prefs[KEY_USER] ?: 0L,
                    swVarNickname = prefs[KEY_NAME].orEmpty(),
                    swVarHeadPic = prefs[KEY_HEAD].orEmpty(),
                )
            }
            deviceId = prefs[KEY_DEVICE].orEmpty()
            hydrated = true
        }
    }

    fun swFuncIsSignedIn(): Boolean = swFuncToken().isNotEmpty()

    fun swFuncToken(): String = swFuncCurrent()?.swVarToken.orEmpty()

    fun swFuncCurrent(): SwSavedSession? {
        swFuncEnsure()
        return session
    }

    fun swFuncSave(token: String, imToken: String, userId: Long, nickname: String, headPic: String = "") {
        synchronized(gate) {
            val keptHead = headPic.ifBlank { session?.swVarHeadPic.orEmpty() }
            session = SwSavedSession(token, imToken, userId, nickname, keptHead)
            hydrated = true
        }
        signals.trySend(Unit)
    }

    fun swFuncSaveHeadPic(headPic: String) {
        if (headPic.isBlank()) return
        synchronized(gate) {
            val current = session ?: return
            session = current.copy(swVarHeadPic = headPic)
            hydrated = true
        }
        signals.trySend(Unit)
    }

    fun swFuncClear() {
        synchronized(gate) {
            session = null
            hydrated = true
        }
        signals.trySend(Unit)
    }

    fun swFuncDeviceId(): String {
        swFuncEnsure()
        val created = synchronized(gate) {
            if (deviceId.isNotEmpty()) return deviceId
            deviceId = java.util.UUID.randomUUID().toString().replace("-", "")
            hydrated = true
            deviceId
        }
        signals.trySend(Unit)
        return created
    }

    private fun swFuncEnsure() {
        if (hydrated) return
        if (Looper.myLooper() == Looper.getMainLooper()) return
        runBlocking { swFuncHydrate() }
    }

    private companion object {
        val KEY_TOKEN = stringPreferencesKey("token")
        val KEY_IM = stringPreferencesKey("im_token")
        val KEY_USER = longPreferencesKey("user_id")
        val KEY_NAME = stringPreferencesKey("nickname")
        val KEY_HEAD = stringPreferencesKey("head_pic")
        val KEY_DEVICE = stringPreferencesKey("device_id")
    }
}

data class SwSavedSession(
    val swVarToken: String,
    val swVarImToken: String,
    val swVarUserId: Long,
    val swVarNickname: String,
    val swVarHeadPic: String = "",
)
