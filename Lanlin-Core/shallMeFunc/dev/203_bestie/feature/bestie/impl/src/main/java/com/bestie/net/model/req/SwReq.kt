package com.bestie.net.model.req
import com.google.gson.annotations.SerializedName
import com.squareup.moshi.JsonClass

import com.squareup.moshi.Json
import com.bestie.net.ext.SwSignInType

@JsonClass(generateAdapter = true)
data class SwDataReq(
    @SerializedName("data")
    @Json(name = "data")
    val swVarData: String,
)

@JsonClass(generateAdapter = true)
data class SwRateReq(
    @SerializedName("busiSource")
    @Json(name = "busiSource")
    val swVarBusiSource: String,
    @SerializedName("rateChannel")
    @Json(name = "rateChannel")
    val swVarRateChannel: String,
    @SerializedName("rateLevel")
    @Json(name = "rateLevel")
    val swVarRateLevel: Int
)

@JsonClass(generateAdapter = true)
data class SwPageReq(
    @SerializedName("offset")
    @Json(name = "offset")
    val swVarOffset: Int,
    @SerializedName("limit")
    @Json(name = "limit")
    val swVarLimit: Int
)

@JsonClass(generateAdapter = true)
data class SwAliveReq(
    @SerializedName("onlineId")
    @Json(name = "onlineId")
    val swVarOnlineId: String?,
    @SerializedName("backGround")
    @Json(name = "backGround")
    val swVarBackGround: String
)

@JsonClass(generateAdapter = true)
data class SwLocationReq(
    @SerializedName("lat")
    @Json(name = "lat")
    val swVarLat: String,
    @SerializedName("lng")
    @Json(name = "lng")
    val swVarLng: String,
    @SerializedName("country")
    @Json(name = "country")
    val swVarCountry: String?,
    @SerializedName("state")
    @Json(name = "state")
    val swVarState: String?,
    @SerializedName("city")
    @Json(name = "city")
    val swVarCity: String?,
    @SerializedName("granted")
    @Json(name = "granted")
    val swVarGranted: Int// [0.未授权 1.已授权]
)

@JsonClass(generateAdapter = true)
data class SwUpdateSettingReq(
    @SerializedName("setValue")
    @Json(name = "setValue")
    val swVarSetValue: String,// [0.未授权 1.已授权]
    @SerializedName("settingType")
    @Json(name = "settingType")
    val swVarSettingType: String// APP_NOTIFY_GRANT: 通知授权
)

@JsonClass(generateAdapter = true)
data class SwSignInReq(
    // 登录方式(可选项：Mobile、Apple、Google)
    @SerializedName("loginType")
    @Json(name = "loginType")
    @SwSignInType val swVarLoginType: String,
    @SerializedName("mobile")
    @Json(name = "mobile")
    val swVarMobile: String = "",
    // 手机号登录验证方式(可选项：Code、Fast、Totp)
    @SerializedName("mobileVerify")
    @Json(name = "mobileVerify")
    val swVarMobileVerify: String = "Code",
    @SerializedName("code")
    @Json(name = "code")
    val swVarCode: String = "",
    @SerializedName("googleCode")
    @Json(name = "googleCode")
    val swVarGoogleCode: String? = "",
    // 数美ID
    @SerializedName("shuMeiDeviceId")
    @Json(name = "shuMeiDeviceId")
    val swVarShuMeiDeviceId: String = "",
    @SerializedName("email")
    @Json(name = "email")
    val swVarEmail: String? = "",
    @SerializedName("password")
    @Json(name = "password")
    val swVarPassword: String? = "",
    @SerializedName("adid")
    @Json(name = "adid")
    val swVarAdid: String? = "",
)
@JsonClass(generateAdapter = true)
data class SwMyUserRequest(
    @SerializedName("ratePopup")
    @Json(name = "ratePopup")
    val swVarRatePopup: String = "False"
)
@JsonClass(generateAdapter = true)
data class SwUserReq(
    @SerializedName("userId")
    @Json(name = "userId")
    val swVarUserId: String?
)
@JsonClass(generateAdapter = true)
data class SwReportReq(
    @SerializedName("friendId")
    @Json(name = "friendId")
    val swVarFriendId: String?,
    @SerializedName("reportType")
    @Json(name = "reportType")
    val swVarReportType: List<String>,
    @SerializedName("detail")
    @Json(name = "detail")
    val swVarDetail: String? = "",
    @SerializedName("pics")
    @Json(name = "pics")
    val swVarPics: List<String>? = listOf()
)
@JsonClass(generateAdapter = true)
data class SwFeedbackReq(
    @SerializedName("details")
    @Json(name = "details")
    val swVarDetails: String,
    @SerializedName("userEmail")
    @Json(name = "userEmail")
    val swVarUserEmail: String
)

@JsonClass(generateAdapter = true)
data class SwSocialCardReq(
    @SerializedName("distance")
    @Json(name = "distance")
    var swVarDistance: Int,
    @SerializedName("minAge")
    @Json(name = "minAge")
    var swVarMinAge: Int,
    @SerializedName("maxAge")
    @Json(name = "maxAge")
    var swVarMaxAge: Int,
    @SerializedName("sexType")
    @Json(name = "sexType")
    var swVarSexType: String?,
    @SerializedName("hobbyTags")
    @Json(name = "hobbyTags")
    var swVarHobbyTags: List<String?>? = listOf()
)

@JsonClass(generateAdapter = true)
data class SwipeReq(
    @SerializedName("friendId")
    @Json(name = "friendId")
    val swVarFriendId: String?,
    @SerializedName("busiSource")
    @Json(name = "busiSource")
    val swVarBusiSource: String?,
    @SerializedName("actionType")
    @Json(name = "actionType")
    val swVarActionType: String?
)

@JsonClass(generateAdapter = true)
data class SwFriendReq(
    @SerializedName("friendId")
    @Json(name = "friendId")
    val swVarFriendId: String?,
)

@JsonClass(generateAdapter = true)
data class SwGroupUserInfoReq(
    @SerializedName("groupId")
    @Json(name = "groupId")
    val swVarGroupId: String?,
)
@JsonClass(generateAdapter = true)
data class SwChatUnlockAlbum(
    @SerializedName("unlockId")
    @Json(name = "unlockId")
    val swVarUnlockId: Int?,
)

@JsonClass(generateAdapter = true)
data class SwOnlineStatusReq(
    @SerializedName("userType")
    @Json(name = "userType")
    val swVarUserType: String?,
    @SerializedName("userIds")
    @Json(name = "userIds")
    val swVarUserIds: List<Long?>
)

@JsonClass(generateAdapter = true)
data class SwSendMsgReq(
    @SerializedName("relationId")
    @Json(name = "relationId")
    val swVarRelationId: String?,
    @SerializedName("contentType")
    @Json(name = "contentType")
    val swVarContentType: String,
    @SerializedName("content")
    @Json(name = "content")
    val swVarContent: String?,
    @SerializedName("videoCover")
    @Json(name = "videoCover")
    val swVarVideoCover: String?,
)

@JsonClass(generateAdapter = true)
data class SwQueryAlbumReq(
    @SerializedName("albumType")
    @Json(name = "albumType")
    val swVarAlbumType: String?,
)
@JsonClass(generateAdapter = true)
data class SwAddAlbumReq(
    @SerializedName("albumType")
    @Json(name = "albumType")
    val swVarAlbumType: String?,
    @SerializedName("albumUrl")
    @Json(name = "albumUrl")
    val swVarAlbumUrl: String?,
    @SerializedName("videoCover")
    @Json(name = "videoCover")
    val swVarVideoCover: String,
    @SerializedName("videoSeconds")
    @Json(name = "videoSeconds")
    val swVarVideoSeconds: Long,
)
@JsonClass(generateAdapter = true)
data class SwDeleteAlbumReq(
    @SerializedName("albumIds")
    @Json(name = "albumIds")
    val swVarAlbumIds: List<String>,
)
@JsonClass(generateAdapter = true)
data class SwUnlockAlbumIdReq(
    @SerializedName("albumId")
    @Json(name = "albumId")
    val swVarAlbumId: String?,
    @SerializedName("albumIds")
    @Json(name = "albumIds")
    val swVarAlbumIds: String?,
    @SerializedName("groupId")
    @Json(name = "groupId")
    val swVarGroupId: String?,
    @SerializedName("msgId")
    @Json(name = "msgId")
    val swVarMsgId: String?,
)


@JsonClass(generateAdapter = true)
data class SwFormReq(
    @SerializedName("tplType")
    @Json(name = "tplType")
    val swVarTplType: String,
    @SerializedName("vipPopup")
    @Json(name = "vipPopup")
    val swVarVipPopup: String,
)
@JsonClass(generateAdapter = true)
data class SwCreateOrderReq(
    @SerializedName("payType")
    @Json(name = "payType")
    val swVarPayType: String,
    @SerializedName("productId")
    @Json(name = "productId")
    val swVarProductId: String,
    @SerializedName("tplId")
    @Json(name = "tplId")
    val swVarTplId: String,
    @SerializedName("rechargeEntry")
    @Json(name = "rechargeEntry")
    val swVarRechargeEntry: String,
    @SerializedName("channelId")
    @Json(name = "channelId")
    val swVarChannelId: String,
    @SerializedName("adid")
    @Json(name = "adid")
    val swVarAdid: String?,
    @SerializedName("rechargeScenario")
    @Json(name = "rechargeScenario")
    val swVarRechargeScenario: String?,
)
@JsonClass(generateAdapter = true)
data class SwGoogleReq(
    @SerializedName("orderNo")
    @Json(name = "orderNo")
    val swVarOrderNo: String?,// 平台订单号
    @SerializedName("productId")
    @Json(name = "productId")
    val swVarProductId: String,
    @SerializedName("orderId")
    @Json(name = "orderId")
    val swVarOrderId: String?,// 三方订单号
    @SerializedName("purchaseToken")
    @Json(name = "purchaseToken")
    val swVarPurchaseToken: String?
)
@JsonClass(generateAdapter = true)
data class SwPayFailReq(
    @SerializedName("orderNo")
    @Json(name = "orderNo")
    val swVarOrderNo: String?,// 平台订单号
    @SerializedName("orderId")
    @Json(name = "orderId")
    val swVarOrderId: String?,// 三方订单号
    @SerializedName("reason")
    @Json(name = "reason")
    val swVarReason: String?
)
@JsonClass(generateAdapter = true)
data class SwBizIdReq(
    @SerializedName("bizId")
    @Json(name = "bizId")
    val swVarBizId: String?
)