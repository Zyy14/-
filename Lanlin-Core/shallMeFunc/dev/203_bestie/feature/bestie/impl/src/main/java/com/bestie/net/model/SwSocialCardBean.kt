package com.bestie.net.model
import com.google.gson.annotations.SerializedName
import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass

import com.bestie.net.ext.SwGenderType
import com.bestie.net.ext.SwVipType


@JsonClass(generateAdapter = true)
data class SwCardBean(
    @SerializedName("paddleCount")
    @Json(name = "paddleCount")
    val swVarPaddleCount: Int,
    @SerializedName("maxCount")
    @Json(name = "maxCount")
    val swVarMaxCount: Int,
    @SerializedName("flashChatCount")
    @Json(name = "flashChatCount")
    val swVarFlashChatCount: Int,
    @SerializedName("nextFlushCardTime")
    @Json(name = "nextFlushCardTime")
    val swVarNextFlushCardTime: Long,
    @SerializedName("userList")
    @Json(name = "userList")
    var swVarUserList: List<SwSocialCardBean> = listOf(),
    @SerializedName("exhaustedBackPics")
    @Json(name = "exhaustedBackPics")
    val swVarExhaustedBackPics: List<String>? = listOf(),
)

@JsonClass(generateAdapter = true)
data class SwSocialCardBean(
    @SerializedName("userId")
    @Json(name = "userId")
    val swVarUserId: String? = "",
    @SerializedName("nickname")
    @Json(name = "nickname")
    val swVarNickname: String? = "",
    @SerializedName("headPic")
    @Json(name = "headPic")
    val swVarHeadPic: String? = "",
    @SerializedName("age")
    @Json(name = "age")
    val swVarAge: Int? = 0,
    @SerializedName("coverPic")
    @Json(name = "coverPic")
    val swVarCoverPic: String? = "",
    @SerializedName("coverPics")
    @Json(name = "coverPics")
    val swVarCoverPics: List<String?> = listOf(),
    @SerializedName("sexType")
    @Json(name = "sexType")
    val swVarSexType: String? = SwGenderType.MALE,
    @SerializedName("location")
    @Json(name = "location")
    val swVarLocation: String? = "",
    @SerializedName("vipType")
    @Json(name = "vipType")
    val swVarVipType: String? = SwVipType.NONE,
    @SerializedName("hobbyTags")
    @Json(name = "hobbyTags")
    val swVarHobbyTags: List<String>? = listOf(),
    @SerializedName("publicPic")
    @Json(name = "publicPic")
    val swVarPublicPic: String? = "",
    @SerializedName("nearby")
    @Json(name = "nearby")
    var swVarNearby: String? = "",
    @SerializedName("aim")
    @Json(name = "aim")
    var swVarAim: String? = "",
    @SerializedName("onlineStatus")
    @Json(name = "onlineStatus")
    val swVarOnlineStatus: String? = "",
    @SerializedName("turnOnsTags")
    @Json(name = "turnOnsTags")
    val swVarTurnOnsTags: List<String>?,
    @SerializedName("homePageBoard")
    @Json(name = "homePageBoard")
    val swVarHomePageBoard: List<SwBannerModel>?
) {
    fun swFuncIsVip() : Boolean = swVarVipType != null && swVarVipType != SwVipType.NONE
}
