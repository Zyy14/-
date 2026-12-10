package com.bestie.net.model
import com.google.gson.annotations.SerializedName
import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass

import com.bestie.net.ext.SwVipType

@JsonClass(generateAdapter = true)
data class SwWlmListBean(
    @SerializedName("wlmCount")
    @Json(name = "wlmCount")
    val swVarWlmCount: Int? = 0,
    @SerializedName("totalCount")
    @Json(name = "totalCount")
    val swVarTotalCount: Int? = 0,
    @SerializedName("userList")
    @Json(name = "userList")
    val swVarUserList: List<SwWlmBean> = listOf()
)

@JsonClass(generateAdapter = true)
data class SwWlmBean(
    @SerializedName("userId")
    @Json(name = "userId")
    val swVarUserId: String,
    @SerializedName("age")
    @Json(name = "age")
    val swVarAge: Int,
    @SerializedName("headPic")
    @Json(name = "headPic")
    val swVarHeadPic: String?,
    @SerializedName("coverPic")
    @Json(name = "coverPic")
    val swVarCoverPic: String?,
    @SerializedName("nickname")
    @Json(name = "nickname")
    val swVarNickname: String?,
    @SerializedName("sexType")
    @Json(name = "sexType")
    val swVarSexType: String?,
    @SerializedName("newIcon")
    @Json(name = "newIcon")
    val swVarNewIcon: String?,
    @SerializedName("distance")
    @Json(name = "distance")
    val swVarDistance: String?,
    @SerializedName("vipType")
    @Json(name = "vipType")
    val swVarVipType: String?,
    @SerializedName("onlineStatus")
    @Json(name = "onlineStatus")
    var swVarOnlineStatus: String?,
    @SerializedName("publicPic")
    @Json(name = "publicPic")
    var swVarPublicPic: String?,
    @SerializedName("aim")
    @Json(name = "aim")
    val swVarAim: String?,
    @SerializedName("coverPics")
    @Json(name = "coverPics")
    val swVarCoverPics: List<String>? = listOf(),
    @SerializedName("hobbyTags")
    @Json(name = "hobbyTags")
    val swVarHobbyTags: List<String>? = listOf(),
    @SerializedName("turnOnsTags")
    @Json(name = "turnOnsTags")
    val swVarTurnOnsTags: List<String>? = listOf()
) {
    fun swFuncIsOnline(): Boolean = swVarOnlineStatus == "Online"
    fun swFuncIsVip(): Boolean = swVarVipType != null && swVarVipType != SwVipType.NONE
}
