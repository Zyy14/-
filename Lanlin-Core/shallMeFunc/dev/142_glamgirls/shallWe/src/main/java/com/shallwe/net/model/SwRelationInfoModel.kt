package com.shallwe.net.model
import com.google.gson.annotations.SerializedName

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
@JsonClass(generateAdapter = true)
data class SwRelationInfoModel(
    @SerializedName("userId")
    @Json(name = "userId")
    val swVarUserId: String?,
    @SerializedName("relationId")
    @Json(name = "relationId")
    val swVarRelationId: String?,
    @SerializedName("onlineStatus")
    @Json(name = "onlineStatus")
    val swVarOnlineStatus: String?,
    @SerializedName("age")
    @Json(name = "age")
    val swVarAge: Int?,
    @SerializedName("receivedPPV")
    @Json(name = "receivedPPV")
    val swVarReceivedPPV: String?,//是否收到过PPV
    @SerializedName("unlockedPPV")
    @Json(name = "unlockedPPV")
    val swVarUnlockedPPV: String?,//是否解锁过PPV
): Parcelable
