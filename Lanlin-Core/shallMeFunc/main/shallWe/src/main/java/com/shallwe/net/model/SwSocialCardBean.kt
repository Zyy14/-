package com.shallwe.net.model

import com.squareup.moshi.Json
import com.shallwe.net.ext.SwGenderType
import com.shallwe.net.ext.SwVipType


data class SwCardBean(
    @Json(name = "paddleCount")
    val swVarPaddleCount: Int,
    @Json(name = "maxCount")
    val swVarMaxCount: Int,
    @Json(name = "flashChatCount")
    val swVarFlashChatCount: Int,
    @Json(name = "nextFlushCardTime")
    val swVarNextFlushCardTime: Long,
    @Json(name = "userList")
    var swVarUserList: List<SwSocialCardBean> = listOf(),
    @Json(name = "exhaustedBackPics")
    val swVarExhaustedBackPics: List<String>? = listOf(),
)

data class SwSocialCardBean(
    @Json(name = "userId")
    val swVarUserId: String? = "",
    @Json(name = "nickname")
    val swVarNickname: String? = "",
    @Json(name = "headPic")
    val swVarHeadPic: String? = "",
    @Json(name = "age")
    val swVarAge: Int? = 0,
    @Json(name = "coverPic")
    val swVarCoverPic: String? = "",
    @Json(name = "coverPics")
    val swVarCoverPics: List<String?> = listOf(),
    @Json(name = "sexType")
    val swVarSexType: String? = SwGenderType.MALE,
    @Json(name = "location")
    val swVarLocation: String? = "",
    @Json(name = "vipType")
    val swVarVipType: String? = SwVipType.NONE,
    @Json(name = "hobbyTags")
    val swVarHobbyTags: List<String>? = listOf(),
    @Json(name = "publicPic")
    val swVarPublicPic: String? = "",
    @Json(name = "nearby")
    var swVarNearby: String? = "",
    @Json(name = "aim")
    var swVarAim: String? = "",
    @Json(name = "onlineStatus")
    val swVarOnlineStatus: String? = "",
    @Json(name = "turnOnsTags")
    val swVarTurnOnsTags: List<String>?,
    @Json(name = "homePageBoard")
    val swVarHomePageBoard: List<SwBannerModel>?
) {
    fun isVip() : Boolean = swVarVipType != null && swVarVipType != SwVipType.NONE
}
