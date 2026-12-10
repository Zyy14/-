package com.bestie.net.model
import com.google.gson.annotations.SerializedName
import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass

import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
@JsonClass(generateAdapter = true)
data class SwOnlineStatusBean(
    @SerializedName("userId")
    @Json(name = "userId")
    val swVarUserId: String?,
    @SerializedName("relationId")
    @Json(name = "relationId")
    val swVarRelationId: String?,
    @SerializedName("onlineStatus")
    @Json(name = "onlineStatus")
    val swVarOnlineStatus: String?
): Parcelable {
    fun swFuncIsOnline(): Boolean {
        return swVarOnlineStatus == "Online"
    }
}


@JsonClass(generateAdapter = true)
data class SwConversationStatusData(
    @SerializedName("onlineStatus")
    @Json(name = "onlineStatus")
    val swVarOnlineStatus: String,
    @SerializedName("age")
    @Json(name = "age")
    val swVarAge: Int,
    @SerializedName("relationId")
    @Json(name = "relationId")
    val swVarRelationId: String,
    @SerializedName("userId")
    @Json(name = "userId")
    val swVarUserId: Int,
    @SerializedName("receivedPPV")
    @Json(name = "receivedPPV")
    var swVarReceivedPPV: String?,
    @SerializedName("unlockedPPV")
    @Json(name = "unlockedPPV")
    val swVarUnlockedPPV: String?
)
