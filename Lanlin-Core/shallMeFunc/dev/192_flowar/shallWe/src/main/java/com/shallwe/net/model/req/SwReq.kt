package com.shallwe.net.model.req

import com.squareup.moshi.Json
import com.shallwe.net.ext.SwSignInType

data class SwDataReq(val data: String)

data class SwRateReq(
    @Json(name = "busiSource")
    val swVarBusiSource: String,
    @Json(name = "rateChannel")
    val swVarRateChannel: String,
    @Json(name = "rateLevel")
    val swVarRateLevel: Int
)

data class SwPageReq(
    @Json(name = "offset")
    val swVarOffset: Int,
    @Json(name = "limit")
    val swVarLimit: Int
)

data class SwAliveReq(
    @Json(name = "onlineId")
    val swVarOnlineId: String?,
    @Json(name = "backGround")
    val swVarBackGround: String
)

data class SwLocationReq(
    @Json(name = "lat")
    val swVarLat: String,
    @Json(name = "lng")
    val swVarLng: String,
    @Json(name = "country")
    val swVarCountry: String?,
    @Json(name = "state")
    val swVarState: String?,
    @Json(name = "city")
    val swVarCity: String?,
    @Json(name = "granted")
    val swVarGranted: Int// [0.未授权 1.已授权]
)

data class SwUpdateSettingReq(
    @Json(name = "setValue")
    val swVarSetValue: String,// [0.未授权 1.已授权]
    @Json(name = "settingType")
    val swVarSettingType: String// APP_NOTIFY_GRANT: 通知授权
)

data class SwSignInReq(
    // 登录方式(可选项：Mobile、Apple、Google)
    @Json(name = "loginType")
    @SwSignInType val swVarLoginType: String,
    @Json(name = "mobile")
    val swVarMobile: String = "",
    // 手机号登录验证方式(可选项：Code、Fast、Totp)
    @Json(name = "mobileVerify")
    val swVarMobileVerify: String = "Code",
    @Json(name = "code")
    val swVarCode: String = "",
    @Json(name = "googleCode")
    val swVarGoogleCode: String? = "",
    // 数美ID
    @Json(name = "shuMeiDeviceId")
    val swVarShuMeiDeviceId: String = "",
    @Json(name = "email")
    val swVarEmail: String? = "",
    @Json(name = "password")
    val swVarPassword: String? = "",
    @Json(name = "adid")
    val swVarAdid: String? = "",
)
data class SwMyUserRequest(
    @Json(name = "ratePopup")
    val swVarRatePopup: String = "False"
)
data class SwUserReq(
    @Json(name = "userId")
    val swVarUserId: String?
)
data class SwReportReq(
    @Json(name = "friendId")
    val swVarFriendId: String?,
    @Json(name = "reportType")
    val swVarReportType: List<String>,
    @Json(name = "detail")
    val swVarDetail: String? = "",
    @Json(name = "pics")
    val swVarPics: List<String>? = listOf()
)
data class SwFeedbackReq(
    @Json(name = "details")
    val swVarDetails: String,
    @Json(name = "userEmail")
    val swVarUserEmail: String
)

data class SwSocialCardReq(
    @Json(name = "distance")
    var swVarDistance: Int,
    @Json(name = "minAge")
    var swVarMinAge: Int,
    @Json(name = "maxAge")
    var swVarMaxAge: Int,
    @Json(name = "sexType")
    var swVarSexType: String?,
    @Json(name = "hobbyTags")
    var swVarHobbyTags: List<String?>? = listOf()
)

data class SwSwipeReq(
    @Json(name = "friendId")
    val swVarFriendId: String?,
    @Json(name = "busiSource")
    val swVarBusiSource: String?,
    @Json(name = "actionType")
    val swVarActionType: String?
)

data class SwFriendReq(val swVarFriendId: String?)

data class SwGroupUserInfoReq(val groupId: String?)
data class SwChatUnlockAlbum(val unlockId: Int?)

data class SwOnlineStatusReq(
    @Json(name = "userType")
    val swVarUserType: String?,
    @Json(name = "userIds")
    val swVarUserIds: List<Long?>
)

data class SwSendMsgReq(
    @Json(name = "relationId")
    val swVarRelationId: String?,
    @Json(name = "contentType")
    val swVarContentType: String,
    @Json(name = "content")
    val swVarContent: String?,
    @Json(name = "videoCover")
    val swVarVideoCover: String?,
)

data class SwQueryAlbumReq(val albumType: String?)
data class SwAddAlbumReq(val albumType: String?, val albumUrl: String?, val swVarVideoCover: String, val videoSeconds: Long)
data class SwDeleteAlbumReq(val albumIds: List<String>)
data class SwUnlockAlbumIdReq(val albumId: String?, val albumIds: String?, val groupId: String?, val msgId: String?)


data class SwFormReq(
    @Json(name = "tplType")
    val swVarTplType: String,
    @Json(name = "vipPopup")
    val swVarVipPopup: String,
)
data class SwCreateOrderReq(
    @Json(name = "payType")
    val swVarPayType: String,
    @Json(name = "productId")
    val swVarProductId: String,
    @Json(name = "tplId")
    val swVarTplId: String,
    @Json(name = "rechargeEntry")
    val swVarRechargeEntry: String,
    @Json(name = "channelId")
    val swVarChannelId: String,
    @Json(name = "adid")
    val swVarAdid: String?,
    @Json(name = "rechargeScenario")
    val swVarRechargeScenario: String?,
)
data class SwGoogleReq(
    @Json(name = "orderNo")
    val swVarOrderNo: String?,// 平台订单号
    @Json(name = "productId")
    val swVarProductId: String,
    @Json(name = "orderId")
    val swVarOrderId: String?,// 三方订单号
    @Json(name = "purchaseToken")
    val swVarPurchaseToken: String?
)
data class SwPayFailReq(
    @Json(name = "orderNo")
    val swVarOrderNo: String?,// 平台订单号
    @Json(name = "orderId")
    val swVarOrderId: String?,// 三方订单号
    @Json(name = "reason")
    val swVarReason: String?
)
data class SwBizIdReq(
    @Json(name = "bizId")
    val swVarBizId: String?
)