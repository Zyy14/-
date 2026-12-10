package com.shallwe.net.model

import com.squareup.moshi.Json
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
data class SwVisitorModel(
    @Json(name = "wlmCount")
    var swVarWlmCount: Int? = 0,
    @Json(name = "totalCount")
    var swVarTotalCount: Int? = 0,
    @Json(name = "userList")
    var swVarUserList: List<SwVisitorUserModel>? = listOf(),
): Parcelable

@Parcelize
data class SwVisitorUserModel(
    @Json(name = "userId")
    var swVarUserId: String?,
    @Json(name = "nickname")
    var swVarNickname: String? = "",
    @Json(name = "headPic")
    var swVarHeadPic: String? = "",
    @Json(name = "age")
    var swVarAge: String? = "",
    @Json(name = "visitorTimes")
    var swVarVisitorTimes: Int? = 0,
): Parcelable