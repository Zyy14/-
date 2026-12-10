package com.shallwe.net.model

import com.squareup.moshi.Json
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
data class SwRelationInfoModel(
    @Json(name = "userId")
    val swVarUserId: String?,
    @Json(name = "relationId")
    val swVarRelationId: String?,
    @Json(name = "onlineStatus")
    val swVarOnlineStatus: String?,
    @Json(name = "age")
    val swVarAge: Int?,
    @Json(name = "receivedPPV")
    val swVarReceivedPPV: String?,//是否收到过PPV
    @Json(name = "unlockedPPV")
    val swVarUnlockedPPV: String?,//是否解锁过PPV
): Parcelable
