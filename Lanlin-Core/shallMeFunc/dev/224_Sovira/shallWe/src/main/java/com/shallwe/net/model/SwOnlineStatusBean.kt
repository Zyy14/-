package com.shallwe.net.model

import com.squareup.moshi.Json
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
data class SwOnlineStatusBean(
    @Json(name = "userId")
    val swVarUserId: String?,
    @Json(name = "relationId")
    val swVarRelationId: String?,
    @Json(name = "onlineStatus")
    val swVarOnlineStatus: String?
): Parcelable {
    fun isOnline(): Boolean {
        return swVarOnlineStatus == "Online"
    }
}


data class SwConversationStatusData(
    @Json(name = "onlineStatus")
    val swVarOnlineStatus: String,
    @Json(name = "age")
    val swVarAge: Int,
    @Json(name = "relationId")
    val swVarRelationId: String,
    @Json(name = "userId")
    val swVarUserId: Int,
    @Json(name = "receivedPPV")
    var swVarReceivedPPV: String?,
    @Json(name = "unlockedPPV")
    val swVarUnlockedPPV: String?
)
