package com.shallwe.net.model

import com.squareup.moshi.Json
import android.os.Parcelable
import com.shallwe.net.ext.SwGenderType
import com.shallwe.net.ext.SwVipType
import com.shallwe.net.ext.isTrue
import kotlinx.parcelize.Parcelize

@Parcelize
data class SwUserInfoBean(
    @Json(name = "userId")
    var swVarUserId: Long,
    @Json(name = "userType")
    var swVarUserType: String?,// 用户类型(可选项：Visitor、Register、Chatter、Model)
    @Json(name = "nickname")
    var swVarNickname: String? = "",
    @Json(name = "headPic")
    var swVarHeadPic: String? = "",
    @Json(name = "headStatus")
    var swVarHeadStatus: String? = "",
    @Json(name = "email")
    var swVarEmail: String? = "",
    @Json(name = "sex")
    var swVarSex: String? = "",
    @Json(name = "age")
    var swVarAge: String? = "",
    @Json(name = "birthDay")
    var swVarBirthDay: String? = "",
    @Json(name = "constellation")
    var swVarConstellation: String? = "",
    @Json(name = "height")
    var swVarHeight: String? = "",
    @Json(name = "weight")
    var swVarWeight: String? = "",
    @Json(name = "hometown")
    var swVarHometown: String? = "",
    @Json(name = "profession")
    var swVarProfession: String? = "",
    @Json(name = "mySign")
    var swVarMySign: String? = "",
    @Json(name = "coverPic")
    var swVarCoverPic: String? = "",
    @Json(name = "coverStatus")
    var swVarCoverStatus: List<String> = listOf(),// 封面审核状态
    @Json(name = "coverPics")
    var swVarCoverPics: List<String> = listOf(),// 封面信息
    @Json(name = "socialAim")
    var swVarSocialAim: String? = "",// 交友目的
    @Json(name = "city")
    var swVarCity: String? = "",// 当前城市
    @Json(name = "ipCity")
    var swVarIpCity: String? = "",// IP城市
    @Json(name = "distance")
    var swVarDistance: String? = "",// 距离
    @Json(name = "stationCityAddr")
    var swVarStationCityAddr: String? = "",// 现居地址
    @Json(name = "black")
    var swVarBlack: String?,// 我是否拉黑对方(可选项：True、False)
    @Json(name = "targetBlack")
    var swVarTargetBlack: String?,// 对方是否拉黑我(可选项：True、False)
    @Json(name = "vipType")
    var swVarVipType: String?,// VIP类型
    @Json(name = "vipExpireDate")
    var swVarVipExpireDate: String? = "",// 会员过期时间
    @Json(name = "flashChatCount")
    var swVarFlashChatCount: Int? = 0,// 闪聊次数
    @Json(name = "wlmCount")
    var swVarWlmCount: Int? = 0,// WLM次数
    @Json(name = "privatePhotoCount")
    var swVarPrivatePhotoCount: Int? = 0,// 解锁照片视频次数
    @Json(name = "privateVideoCount")
    var swVarPrivateVideoCount: Int? = 0,// 解锁私密视频次数
    @Json(name = "hobbyTags")
    val swVarHobbyTags: List<String>? = listOf(),
    @Json(name = "hobbyTagContents")
    val swVarHobbyTagContents: List<String>? = listOf(),
    @Json(name = "turnOnsTags")
    var swVarTurnOnsTags: List<String>? = listOf(),
    @Json(name = "freeFlashChatCount")
    var swVarFreeFlashChatCount: Int? = 0,// 免费闪聊次数
    @Json(name = "timeLimitPremiumTtl")
    val swVarTimeLimitPremiumTtl: Long? = 0,// 限时优惠
    @Json(name = "ratePopup")
    val swVarRatePopup: String?,// 是否展示评价弹窗
    @Json(name = "googlePopup")
    val swVarGooglePopup: String?,// 是否展示GP弹窗
    @Json(name = "onlineStatus")
    val swVarOnlineStatus: String?,
    @Json(name = "popupConditions")
    val swVarPopupConditions: List<String>?,// 评价弹窗触发条件
    @Json(name = "lowUser")
    val swVarLowUser: String?,// 是否白嫖用户
    @Json(name = "newUser")
    val swVarNewUser: String?,// 是否新注册用户(24h)
    @Json(name = "regFirstDay")
    val swVarRegFirstDay: String?,// 是否注册当天(UTC-5)
    @Json(name = "organic")
    val swVarOrganic: String?,// 是否自然量用户
    @Json(name = "usedFlashChat")
    val swVarUsedFlashChat: String?,// 是否使用过flc
    @Json(name = "visitorCnt")
    val swVarVisitorCnt: Int?,
    @Json(name = "hasBuyVip")
    val swVarHasBuyVip: String?,
): Parcelable {

    fun isVip(): Boolean = swVarVipType != null && swVarVipType != SwVipType.NONE

    fun swFuncIsMale(): Boolean = swVarSex == SwGenderType.MALE

    fun swFuncIsLowUser(): Boolean = swVarLowUser?.isTrue() == true

    fun swFuncIsUsedFLC(): Boolean = swVarUsedFlashChat?.isTrue() == true

    fun swFuncHasFreeFLCCount(): Boolean = (swVarFreeFlashChatCount ?: 0) > 0
}
