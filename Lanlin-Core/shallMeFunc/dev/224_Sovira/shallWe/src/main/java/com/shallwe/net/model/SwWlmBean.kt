package com.shallwe.net.model

import com.squareup.moshi.Json
import com.shallwe.net.ext.SwVipType

data class SwWlmListBean(
    @Json(name = "wlmCount")
    val swVarWlmCount: Int? = 0,
    @Json(name = "totalCount")
    val swVarTotalCount: Int? = 0,
    @Json(name = "userList")
    val swVarUserList: List<SwWlmBean> = listOf()
)

data class SwWlmBean(
    @Json(name = "userId")
    val swVarUserId: String,
    @Json(name = "age")
    val swVarAge: Int,
    @Json(name = "headPic")
    val swVarHeadPic: String?,
    @Json(name = "coverPic")
    val swVarCoverPic: String?,
    @Json(name = "nickname")
    val swVarNickname: String?,
    @Json(name = "sexType")
    val swVarSexType: String?,
    @Json(name = "newIcon")
    val swVarNewIcon: String?,
    @Json(name = "distance")
    val swVarDistance: String?,
    @Json(name = "vipType")
    val swVarVipType: String?,
    @Json(name = "onlineStatus")
    var swVarOnlineStatus: String?,
    @Json(name = "publicPic")
    var swVarPublicPic: String?,
    @Json(name = "aim")
    val swVarAim: String?,
    @Json(name = "coverPics")
    val swVarCoverPics: List<String>? = listOf(),
    @Json(name = "hobbyTags")
    val swVarHobbyTags: List<String>? = listOf(),
    @Json(name = "turnOnsTags")
    val swVarTurnOnsTags: List<String>? = listOf()
) {
    fun isOnline(): Boolean = swVarOnlineStatus == "Online"
    fun isVip(): Boolean = swVarVipType != null && swVarVipType != SwVipType.NONE
}
