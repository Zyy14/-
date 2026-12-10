package com.bestie.nav

import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
sealed interface SwContentRoute : Parcelable {
    @Parcelize
    data object SwHub : SwContentRoute

    @Parcelize
    data class SwPerson(val swVarUserId: String, val swVarFrom: String) : SwContentRoute

    @Parcelize
    data class SwThread(
        val swVarUserId: String,
        val swVarRelationId: String,
        val swVarNickname: String,
        val swVarAvatar: String,
    ) : SwContentRoute

    @Parcelize
    data class SwVoice(val swVarName: String, val swVarAvatar: String) : SwContentRoute

    @Parcelize
    data object SwEdit : SwContentRoute

    @Parcelize
    data object SwFeedback : SwContentRoute

    @Parcelize
    data object SwHelp : SwContentRoute

    @Parcelize
    data object SwVisitors : SwContentRoute

    @Parcelize
    data class SwWeb(val swVarTitle: String, val swVarUrl: String) : SwContentRoute

    @Parcelize
    data class SwPay(val swVarKind: String, val swVarScenario: String) : SwContentRoute

    @Parcelize
    data class SwConnect(
        val swVarMineAvatar: String,
        val swVarMineName: String,
        val swVarTargetAvatar: String,
        val swVarTargetName: String,
        val swVarTargetMeta: String,
        val swVarUserId: String,
        val swVarNickname: String,
        val swVarCover: String,
        val swVarAge: Int,
        val swVarOnline: Boolean,
        val swVarDistance: String,
        val swVarSource: String,
    ) : SwContentRoute

    @Parcelize
    data class SwFlash(
        val swVarUserId: String,
        val swVarNickname: String,
        val swVarCover: String,
        val swVarAge: Int,
        val swVarOnline: Boolean,
        val swVarDistance: String,
        val swVarMineAvatar: String,
        val swVarSource: String,
    ) : SwContentRoute
}
