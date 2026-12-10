package com.whispr.api

import android.app.Application
import android.content.Context
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

data class SwHostOptions(
    val swVarServerUrl: String? = null,
    /** Already-decrypted Rong app key. When set, the cipher is not decrypted again. */
    val swVarImKey: String? = null,
    val swVarImKeyCipher: String? = null,
    val swVarImUsesBeijing: Boolean? = null,
    val swVarImageUrl: String? = null,
    val swVarDisplayName: String? = null,
    val swVarProductName: String? = null,
    val swVarTermsUrl: String? = null,
    val swVarPrivacyUrl: String? = null,
    val swVarCustomerEmail: String? = null,
    val swVarVersionName: String? = null,
    val swVarVersionCode: Int? = null,
    val swVarDeviceId: String? = null,
    val swVarSyncImWhenHostConnected: Boolean = false,
)

interface SwHostBridge {
    fun Init(application: Application, options: SwHostOptions? = null)
    fun Start(
        context: Context,
        token: String,
        imToken: String?,
        userId: Long,
        nickname: String,
        headPic: String = "",
    )
}

object SwHost {
    @Volatile
    var bridge: SwHostBridge? = null

    fun Init(application: Application, options: SwHostOptions? = null) {
        bridge().Init(application, options)
    }

    fun Start(
        context: Context,
        token: String,
        imToken: String?,
        userId: Long,
        nickname: String,
        headPic: String = "",
    ) {
        bridge().Start(context, token, imToken, userId, nickname, headPic)
    }

    private fun bridge(): SwHostBridge = bridge ?: error("Whispr impl is not linked")
}

@Parcelize
sealed interface SwDestination : Parcelable {
    @Parcelize
    data object SwBoot : SwDestination

    @Parcelize
    data object SwLogin : SwDestination

    @Parcelize
    data object SwTabs : SwDestination

    @Parcelize
    data class SwDetail(val userId: String, val from: String) : SwDestination

    @Parcelize
    data class SwChat(
        val userId: String,
        val relationId: String,
        val nickname: String,
        val avatar: String,
    ) : SwDestination

    @Parcelize
    data object SwEdit : SwDestination

    @Parcelize
    data object SwVisitors : SwDestination

    @Parcelize
    data object SwFeedback : SwDestination

    @Parcelize
    data class SwWeb(val title: String, val url: String) : SwDestination

    @Parcelize
    data class SwPay(val kind: String, val scenario: String) : SwDestination

    @Parcelize
    data class SwConnect(
        val mineAvatar: String,
        val mineName: String,
        val targetAvatar: String,
        val targetName: String,
        val targetMeta: String,
        val userId: String,
        val nickname: String,
        val cover: String,
        val age: Int,
        val online: Boolean,
        val distance: String,
        val source: String,
    ) : SwDestination

    @Parcelize
    data class SwFlash(
        val userId: String,
        val nickname: String,
        val cover: String,
        val age: Int,
        val online: Boolean,
        val distance: String,
        val mineAvatar: String,
        val source: String,
    ) : SwDestination
}
