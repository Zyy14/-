package com.shallwe.net.model
import com.google.gson.annotations.SerializedName

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
@JsonClass(generateAdapter = true)
data class SwVisitorModel(
    @SerializedName("wlmCount")
    @Json(name = "wlmCount")
    var swVarWlmCount: Int? = 0,
    @SerializedName("totalCount")
    @Json(name = "totalCount")
    var swVarTotalCount: Int? = 0,
    @SerializedName("userList")
    @Json(name = "userList")
    var swVarUserList: List<SwVisitorUserModel>? = listOf(),
): Parcelable

@Parcelize
@JsonClass(generateAdapter = true)
data class SwVisitorUserModel(
    @SerializedName("userId")
    @Json(name = "userId")
    var swVarUserId: String?,
    @SerializedName("nickname")
    @Json(name = "nickname")
    var swVarNickname: String? = "",
    @SerializedName("headPic")
    @Json(name = "headPic")
    var swVarHeadPic: String? = "",
    @SerializedName("age")
    @Json(name = "age")
    var swVarAge: String? = "",
    @SerializedName("visitorTimes")
    @Json(name = "visitorTimes")
    var swVarVisitorTimes: Int? = 0,
): Parcelable