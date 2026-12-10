package com.shallwe.data.db

import dev.zacsweers.metro.AppScope
import dev.zacsweers.metro.Inject
import dev.zacsweers.metro.SingleIn

@SingleIn(AppScope::class)
@Inject
class SwSessionStore(
    private val swVarDatabase: SwDatabase,
) {
    fun swFuncIsSignedIn(): Boolean = swFuncToken().isNotEmpty()

    fun swFuncToken(): String = swFuncCurrent()?.swVarToken.orEmpty()

    fun swFuncCurrent(): SwSavedSession? = swVarDatabase.sessionQueries.selectSession().executeAsOneOrNull()?.let { row ->
        SwSavedSession(
            swVarToken = row.token,
            swVarImToken = row.imToken,
            swVarUserId = row.userId,
            swVarNickname = row.nickname,
            swVarHeadPic = swVarDatabase.sessionQueries.selectPref("head_pic").executeAsOneOrNull().orEmpty(),
        )
    }

    fun swFuncSave(token: String, imToken: String, userId: Long, nickname: String, headPic: String = "") {
        swVarDatabase.sessionQueries.upsertSession(
            token = token,
            im_token = imToken,
            user_id = userId,
            nickname = nickname,
        )
        swVarDatabase.sessionQueries.upsertPref("head_pic", headPic)
    }

    fun swFuncSaveHeadPic(headPic: String) {
        if (headPic.isBlank()) return
        swVarDatabase.sessionQueries.upsertPref("head_pic", headPic)
    }

    fun swFuncClear() {
        swVarDatabase.sessionQueries.deleteSession()
        swVarDatabase.sessionQueries.upsertPref("head_pic", "")
    }

    fun swFuncDeviceId(): String {
        val existing = swVarDatabase.sessionQueries.selectDevice().executeAsOneOrNull()
        if (existing != null) return existing
        val created = java.util.UUID.randomUUID().toString().replace("-", "")
        swVarDatabase.sessionQueries.upsertDevice(created)
        return created
    }
}

data class SwSavedSession(
    val swVarToken: String,
    val swVarImToken: String,
    val swVarUserId: Long,
    val swVarNickname: String,
    val swVarHeadPic: String = "",
)
