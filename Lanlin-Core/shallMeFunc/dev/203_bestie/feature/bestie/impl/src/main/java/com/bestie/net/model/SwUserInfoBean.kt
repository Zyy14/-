package com.bestie.net.model
import com.google.gson.annotations.SerializedName
import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass

import android.os.Parcelable
import com.bestie.net.ext.SwGenderType
import com.bestie.net.ext.SwVipType
import com.bestie.net.ext.isTrue
import kotlinx.parcelize.Parcelize

@Parcelize
@JsonClass(generateAdapter = true)
data class SwUserInfoBean(
    @SerializedName("userId")
    @Json(name = "userId")
    var swVarUserId: Long,
    @SerializedName("userType")
    @Json(name = "userType")
    var swVarUserType: String?,// 用户类型(可选项：Visitor、Register、Chatter、Model)
    @SerializedName("nickname")
    @Json(name = "nickname")
    var swVarNickname: String? = "",
    @SerializedName("headPic")
    @Json(name = "headPic")
    var swVarHeadPic: String? = "",
    @SerializedName("headStatus")
    @Json(name = "headStatus")
    var swVarHeadStatus: String? = "",
    @SerializedName("email")
    @Json(name = "email")
    var swVarEmail: String? = "",
    @SerializedName("sex")
    @Json(name = "sex")
    var swVarSex: String? = "",
    @SerializedName("age")
    @Json(name = "age")
    var swVarAge: String? = "",
    @SerializedName("birthDay")
    @Json(name = "birthDay")
    var swVarBirthDay: String? = "",
    @SerializedName("constellation")
    @Json(name = "constellation")
    var swVarConstellation: String? = "",
    @SerializedName("height")
    @Json(name = "height")
    var swVarHeight: String? = "",
    @SerializedName("weight")
    @Json(name = "weight")
    var swVarWeight: String? = "",
    @SerializedName("hometown")
    @Json(name = "hometown")
    var swVarHometown: String? = "",
    @SerializedName("profession")
    @Json(name = "profession")
    var swVarProfession: String? = "",
    @SerializedName("mySign")
    @Json(name = "mySign")
    var swVarMySign: String? = "",
    @SerializedName("coverPic")
    @Json(name = "coverPic")
    var swVarCoverPic: String? = "",
    @SerializedName("coverStatus")
    @Json(name = "coverStatus")
    var swVarCoverStatus: List<String> = listOf(),// 封面审核状态
    @SerializedName("coverPics")
    @Json(name = "coverPics")
    var swVarCoverPics: List<String> = listOf(),// 封面信息
    @SerializedName("socialAim")
    @Json(name = "socialAim")
    var swVarSocialAim: String? = "",// 交友目的
    @SerializedName("city")
    @Json(name = "city")
    var swVarCity: String? = "",// 当前城市
    @SerializedName("ipCity")
    @Json(name = "ipCity")
    var swVarIpCity: String? = "",// IP城市
    @SerializedName("distance")
    @Json(name = "distance")
    var swVarDistance: String? = "",// 距离
    @SerializedName("stationCityAddr")
    @Json(name = "stationCityAddr")
    var swVarStationCityAddr: String? = "",// 现居地址
    @SerializedName("black")
    @Json(name = "black")
    var swVarBlack: String?,// 我是否拉黑对方(可选项：True、False)
    @SerializedName("targetBlack")
    @Json(name = "targetBlack")
    var swVarTargetBlack: String?,// 对方是否拉黑我(可选项：True、False)
    @SerializedName("vipType")
    @Json(name = "vipType")
    var swVarVipType: String?,// VIP类型
    @SerializedName("vipExpireDate")
    @Json(name = "vipExpireDate")
    var swVarVipExpireDate: String? = "",// 会员过期时间
    @SerializedName("flashChatCount")
    @Json(name = "flashChatCount")
    var swVarFlashChatCount: Int? = 0,// 闪聊次数
    @SerializedName("wlmCount")
    @Json(name = "wlmCount")
    var swVarWlmCount: Int? = 0,// WLM次数
    @SerializedName("privatePhotoCount")
    @Json(name = "privatePhotoCount")
    var swVarPrivatePhotoCount: Int? = 0,// 解锁照片视频次数
    @SerializedName("privateVideoCount")
    @Json(name = "privateVideoCount")
    var swVarPrivateVideoCount: Int? = 0,// 解锁私密视频次数
    @SerializedName("hobbyTags")
    @Json(name = "hobbyTags")
    val swVarHobbyTags: List<String>? = listOf(),
    @SerializedName("hobbyTagContents")
    @Json(name = "hobbyTagContents")
    val swVarHobbyTagContents: List<String>? = listOf(),
    @SerializedName("turnOnsTags")
    @Json(name = "turnOnsTags")
    var swVarTurnOnsTags: List<String>? = listOf(),
    @SerializedName("freeFlashChatCount")
    @Json(name = "freeFlashChatCount")
    var swVarFreeFlashChatCount: Int? = 0,// 免费闪聊次数
    @SerializedName("timeLimitPremiumTtl")
    @Json(name = "timeLimitPremiumTtl")
    val swVarTimeLimitPremiumTtl: Long? = 0,// 限时优惠
    @SerializedName("ratePopup")
    @Json(name = "ratePopup")
    val swVarRatePopup: String?,// 是否展示评价弹窗
    @SerializedName("googlePopup")
    @Json(name = "googlePopup")
    val swVarGooglePopup: String?,// 是否展示GP弹窗
    @SerializedName("onlineStatus")
    @Json(name = "onlineStatus")
    val swVarOnlineStatus: String?,
    @SerializedName("popupConditions")
    @Json(name = "popupConditions")
    val swVarPopupConditions: List<String>?,// 评价弹窗触发条件
    @SerializedName("lowUser")
    @Json(name = "lowUser")
    val swVarLowUser: String?,// 是否白嫖用户
    @SerializedName("newUser")
    @Json(name = "newUser")
    val swVarNewUser: String?,// 是否新注册用户(24h)
    @SerializedName("regFirstDay")
    @Json(name = "regFirstDay")
    val swVarRegFirstDay: String?,// 是否注册当天(UTC-5)
    @SerializedName("organic")
    @Json(name = "organic")
    val swVarOrganic: String?,// 是否自然量用户
    @SerializedName("usedFlashChat")
    @Json(name = "usedFlashChat")
    val swVarUsedFlashChat: String?,// 是否使用过flc
    @SerializedName("visitorCnt")
    @Json(name = "visitorCnt")
    val swVarVisitorCnt: Int?,
    @SerializedName("hasBuyVip")
    @Json(name = "hasBuyVip")
    val swVarHasBuyVip: String?,
): Parcelable {

    fun swFuncIsVip(): Boolean = swVarVipType != null && swVarVipType != SwVipType.NONE

    fun swFuncIsMale(): Boolean = swVarSex == SwGenderType.MALE

    fun swFuncIsLowUser(): Boolean = swVarLowUser?.isTrue() == true

    fun swFuncIsUsedFLC(): Boolean = swVarUsedFlashChat?.isTrue() == true

    fun swFuncHasFreeFLCCount(): Boolean = (swVarFreeFlashChatCount ?: 0) > 0
}
