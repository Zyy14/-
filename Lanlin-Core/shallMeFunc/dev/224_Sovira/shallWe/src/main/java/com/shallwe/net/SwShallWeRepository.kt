package com.shallwe.net

import com.shallwe.net.model.SwBannerModel
import com.shallwe.net.model.SwBaseBean
import com.shallwe.net.model.SwCardBean
import com.shallwe.net.model.SwCardInfoBean
import com.shallwe.net.model.SwChatBasicBean
import com.shallwe.net.model.SwConfigInfoBean
import com.shallwe.net.model.SwConversationStatusData
import com.shallwe.net.model.SwDestroyCheckBean
import com.shallwe.net.model.SwGiftPanelModel
import com.shallwe.net.model.SwLabelModel
import com.shallwe.net.model.SwLimitPremiumModel
import com.shallwe.net.model.SwLookingForBean
import com.shallwe.net.model.SwOccupationBean
import com.shallwe.net.model.SwOnlineBean
import com.shallwe.net.model.SwOnlineStatusBean
import com.shallwe.net.model.SwOrderBean
import com.shallwe.net.model.SwOssBean
import com.shallwe.net.model.SwPPABean
import com.shallwe.net.model.SwPPVPromoteBean
import com.shallwe.net.model.SwPopupInfoModel
import com.shallwe.net.model.SwRechargePrivilegeBean
import com.shallwe.net.model.SwRechargeProductBean
import com.shallwe.net.model.SwRechargeStatusModel
import com.shallwe.net.model.SwRelationInfoModel
import com.shallwe.net.model.SwReportBean
import com.shallwe.net.model.SwSendMessageBean
import com.shallwe.net.model.SwSignInBean
import com.shallwe.net.model.SwSocialCardBean
import com.shallwe.net.model.SwSwipeBean
import com.shallwe.net.model.SwUnlockBean
import com.shallwe.net.model.SwUserInfoBean
import com.shallwe.net.model.SwVersionBean
import com.shallwe.net.model.SwVisitorModel
import com.shallwe.net.model.SwWlmListBean
import com.shallwe.net.model.req.SwAddAlbumReq
import com.shallwe.net.model.req.SwAliveReq
import com.shallwe.net.model.req.SwBizIdReq
import com.shallwe.net.model.req.SwChatUnlockAlbum
import com.shallwe.net.model.req.SwCreateOrderReq
import com.shallwe.net.model.req.SwDeleteAlbumReq
import com.shallwe.net.model.req.SwFeedbackReq
import com.shallwe.net.model.req.SwFormReq
import com.shallwe.net.model.req.SwFriendReq
import com.shallwe.net.model.req.SwGoogleReq
import com.shallwe.net.model.req.SwGroupUserInfoReq
import com.shallwe.net.model.req.SwLocationReq
import com.shallwe.net.model.req.SwMyUserRequest
import com.shallwe.net.model.req.SwOnlineStatusReq
import com.shallwe.net.model.req.SwPageReq
import com.shallwe.net.model.req.SwPayFailReq
import com.shallwe.net.model.req.SwQueryAlbumReq
import com.shallwe.net.model.req.SwRateReq
import com.shallwe.net.model.req.SwReportReq
import com.shallwe.net.model.req.SwSendMsgReq
import com.shallwe.net.model.req.SwSignInReq
import com.shallwe.net.model.req.SwSocialCardReq
import com.shallwe.net.model.req.SwSwipeReq
import com.shallwe.net.model.req.SwUnlockAlbumIdReq
import com.shallwe.net.model.req.SwUpdateSettingReq
import com.shallwe.net.model.req.SwUserReq
import com.shallwe.net.ext.SwMediaType
import com.shallwe.net.ext.SwMsgType
import com.shallwe.net.ext.SwRechargeType
import com.shallwe.net.ext.SwSignInType
import com.shallwe.net.ext.toJson
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import retrofit2.Response

import dev.zacsweers.metro.AppScope
import dev.zacsweers.metro.Inject
import dev.zacsweers.metro.SingleIn

@SingleIn(AppScope::class)
@Inject
class SwShallWeRepository(
    private val swVarApi: SwShallWeApi,
    private val swVarSession: com.shallwe.data.db.SwSessionStore,
) {

    fun Map<String, Any?>.swFuncToRequestBody(): RequestBody {
        return this.toJson().toRequestBody("application/json".toMediaType())
    }

    suspend fun swFuncPostData(url: String?, map: Map<Any?, Any?>): SwNetState<Any?> {
        return swVarApi.swFuncPostData(url, map.toJson().toRequestBody("application/json".toMediaType())).toNetState(swVarSession)
    }

    suspend fun swFuncGiftPanel(): SwNetState<SwGiftPanelModel?> = swVarApi.swFuncGiftPanel().toNetState(swVarSession)

    suspend fun swFuncBanners(bannerType: String = "RelationBanner"): SwNetState<List<SwBannerModel>?> {
        val params = HashMap<String, Any?>()
        params["bannerType"] = bannerType
        return swVarApi.swFuncBanners(params.swFuncToRequestBody()).toNetState(swVarSession)
    }

    suspend fun swFuncPopupInfo(): SwNetState<SwPopupInfoModel?> {
        val params = HashMap<String, Any?>()
        return swVarApi.swFuncPopupInfo(params.swFuncToRequestBody()).toNetState(swVarSession)
    }

    suspend fun swFuncHomeInfo(): SwNetState<SwSocialCardBean?> {
        return swVarApi.swFuncHomeInfo().toNetState(swVarSession)
    }

    suspend fun swFuncEventTrack(swVarUserId: String, logs: List<Map<String, Any?>>): Response<SwBaseBean<Any?>> {
        val params = mutableMapOf<String, Any?>()
        params["userId"] = swVarUserId
        params["events"] = logs
        return swVarApi.swFuncEventTrack(params.swFuncToRequestBody())
    }

    suspend fun swFuncConfigInfo(): Response<SwBaseBean<SwConfigInfoBean?>> = swVarApi.swFuncConfigInfo()

    suspend fun swFuncUserRate(busiSource: String, level: Int, channel: String = "AppRate"): SwNetState<Any?> =
        swVarApi.swFuncUserRate(SwRateReq(busiSource, channel, level)).toNetState(swVarSession)

    suspend fun swFuncOnline(): SwNetState<SwOnlineBean?> = swVarApi.swFuncOnline().toNetState(swVarSession)

    suspend fun swFuncAlive(onlineId: String?, background: String): Response<SwBaseBean<Any?>> =
        swVarApi.swFuncAlive(SwAliveReq(onlineId, background))

    suspend fun swFuncNewVersion(): SwNetState<SwVersionBean?> =
        swVarApi.swFuncNewVersion("{}".toRequestBody("application/json".toMediaType())).toNetState(swVarSession)

    suspend fun swFuncUpdateLocation(
        lat: String,
        lng: String,
        country: String?,
        state: String?,
        city: String?,
        granted: Int
    ): Response<SwBaseBean<Any?>> = swVarApi.swFuncUpdateLocation(
        SwLocationReq(lat, lng, country, state, city, granted)
    )

    suspend fun swFuncUpdateSetting(settingType: String, setValue: String): Response<SwBaseBean<Any?>> =
        swVarApi.swFuncUpdateSetting(SwUpdateSettingReq(setValue, settingType))

    suspend fun swFuncOssAuth(): Response<SwBaseBean<SwOssBean>> = swVarApi.swFuncOssAuth()

    suspend fun swFuncInitTag2(tagType: String): Response<SwBaseBean<List<SwLabelModel>?>> = swVarApi.swFuncInitTag2(mapOf("tagType" to tagType).swFuncToRequestBody())

    suspend fun swFuncInitOccupation(): Response<SwBaseBean<List<SwOccupationBean>?>> =
        swVarApi.swFuncInitOccupation()

    suspend fun swFuncInitLookingFor(): Response<SwBaseBean<List<SwLookingForBean>?>> =
        swVarApi.swFuncInitLookingFor()

    suspend fun swFuncInitReportType(): SwNetState<List<SwReportBean>?> =
        swVarApi.swFuncInitReportType().toNetState(swVarSession)


    suspend fun swFuncSigIn(
        @SwSignInType loginType: String,
        mobile: String = "",
        code: String = "",
        googleCode: String? = "",
        email: String? = "",
        password: String? = "",
        adid: String? = "",
    ): SwNetState<SwSignInBean?> =
        swVarApi.swFuncSigIn(
            SwSignInReq(
                loginType,
                swVarMobile = mobile,
                swVarCode = code,
                swVarGoogleCode = googleCode,
                swVarEmail = email,
                swVarPassword = password,
                swVarAdid = adid,
            )
        ).toNetState(swVarSession)

    suspend fun swFuncSignOut(): SwNetState<Any?> = swVarApi.swFuncSignOut().toNetState(swVarSession)

    suspend fun swFuncMyInfo(ratePopup: String = "False"): SwNetState<SwUserInfoBean?> = swVarApi.swFuncMyInfo(SwMyUserRequest(ratePopup)).toNetState(swVarSession)

    suspend fun swFuncUserHomePage(swVarUserId: String?): SwNetState<SwUserInfoBean?> =
        swVarApi.swFuncUserHomePage(SwUserReq(swVarUserId)).toNetState(swVarSession)

    suspend fun swFuncUserDataInfo(): SwNetState<SwUserInfoBean?> =
        swVarApi.swFuncUserDataInfo().toNetState(swVarSession)

    suspend fun swFuncUpdateUserInfo(
        swVarNickname: String? = null,// 用户昵称(长度限制：1-30)
        birthday: String? = null,
        mySign: String? = null,// 个性签名(长度限制：1-200)
        swVarHeadPic: String? = null,
        height: String? = null,
        weight: String? = null,
        swVarHometown: String? = null,
        swVarProfession: String? = null,// 职业
        swVarHobbyTags: List<String?> = listOf(),// 爱好标签
        swVarSocialAim: String? = null,// 交友目的
        swVarCoverPics: List<String?>? = null,// 用户封面照片
        sex: String? = null,
        swVarTurnOnsTags: List<String?>? = null,
    ): SwNetState<Any?> {
        val map = HashMap<String, Any>()
        try {
            if (swVarNickname?.isNotEmpty() == true)
                map["nickname"] = swVarNickname
            if (birthday?.isNotEmpty() == true)
                map["birthday"] = birthday
            if (mySign?.isNotEmpty() == true)
                map["mySign"] = mySign
            if (swVarHeadPic?.isNotEmpty() == true)
                map["headPic"] = swVarHeadPic
            if (height?.isNotEmpty() == true)
                map["height"] = height
            if (weight?.isNotEmpty() == true)
                map["weight"] = weight
            if (swVarHometown?.isNotEmpty() == true)
                map["hometown"] = swVarHometown
            if (swVarProfession?.isNotEmpty() == true)
                map["profession"] = swVarProfession
            if (swVarHobbyTags.isNotEmpty())
                map["hobbyTags"] = swVarHobbyTags
            if (swVarSocialAim?.isNotEmpty() == true)
                map["socialAim"] = swVarSocialAim
            if (swVarCoverPics != null)
                map["coverPics"] = swVarCoverPics
            if (sex?.isNotEmpty() == true)
                map["sex"] = sex
            if (swVarTurnOnsTags != null)
                map["turnOnsTags"] = swVarTurnOnsTags
        } catch (e: Exception) {
        }
        return swVarApi.swFuncUpdateUserInfo(map.toJson().toRequestBody("application/json".toMediaType())).toNetState(swVarSession)
    }

    suspend fun swFuncReport(friendId: String?, reportType: List<String>, detail: String, pics: List<String> = listOf()): SwNetState<Any?> =
        swVarApi.swFuncReport(SwReportReq(friendId, reportType, detail, pics)).toNetState(swVarSession)

    suspend fun swFuncFeedback(details: String, email: String = ""): SwNetState<Any?> =
        swVarApi.swFuncFeedback(SwFeedbackReq(details, email)).toNetState(swVarSession)

    suspend fun swFuncDestroyCheck(): SwNetState<SwDestroyCheckBean?> = swVarApi.swFuncDestroyCheck().toNetState(swVarSession)

    suspend fun swFuncDestroyAccount(): SwNetState<Any?> {
        val body = mapOf(Pair("otherReason", "destroy account")).toJson()
        return swVarApi.swFuncDestroyAccount(body.toRequestBody("application/json".toMediaType())).toNetState(swVarSession)
    }


    suspend fun swFuncCards(
        distance: Int,
        minAge: Int,
        maxAge: Int,
        sexType: String?,
        swVarHobbyTags: List<String?>? = listOf()
    ): SwNetState<SwCardBean?> =
        swVarApi.swFuncCards(SwSocialCardReq(distance, minAge, maxAge, sexType, swVarHobbyTags)).toNetState(swVarSession)

    suspend fun swFuncCardInfo(): SwNetState<SwCardInfoBean?> =
        swVarApi.swFuncCardInfo().toNetState(swVarSession)


    suspend fun swFuncFlashChat(friendId: String?, busiSource: String?, actionType: String?, firstMsg: String = ""): SwNetState<SwSwipeBean?> {
        val params = mutableMapOf<String, Any?>()
        params["friendId"] = friendId
        params["busiSource"] = busiSource
        params["actionType"] = actionType
        if (firstMsg.isNotEmpty()){
            params["firstMsg"] = firstMsg
        }
        return swVarApi.swFuncFlashChat(params.swFuncToRequestBody()).toNetState(swVarSession)
    }

    suspend fun swFuncLeft(friendId: String?, busiSource: String?, actionType: String?): SwNetState<SwSwipeBean?> =
        swVarApi.swFuncLeft(SwSwipeReq(friendId, busiSource, actionType)).toNetState(swVarSession)

    suspend fun swFuncRight(friendId: String?, busiSource: String?, actionType: String?): SwNetState<SwSwipeBean?> =
        swVarApi.swFuncRight(SwSwipeReq(friendId, busiSource, actionType)).toNetState(swVarSession)

    suspend fun swFuncWlmPage(offset: Int, limit: Int): SwNetState<SwWlmListBean?> =
        swVarApi.swFuncWlmPage(SwPageReq(offset, limit)).toNetState(swVarSession)

    suspend fun swFuncWlmLiked(offset: Int, limit: Int): SwNetState<SwWlmListBean?> =
        swVarApi.swFuncWlmLiked(SwPageReq(offset, limit)).toNetState(swVarSession)

    suspend fun swFuncUnlockWlm(friendId: String, busiSource: String? = "", actionType: String? = ""): SwNetState<SwSwipeBean?> =
        swVarApi.swFuncUnlockWlm(SwSwipeReq(friendId, busiSource, actionType)).toNetState(swVarSession)

    suspend fun swFuncAddBlack(friendId: String?): SwNetState<Any?> =
        swVarApi.swFuncAddBlack(SwFriendReq(friendId)).toNetState(swVarSession)

    suspend fun swFuncOnlineStatus(userType: String?, userIds: List<Long?>): SwNetState<Map<String, SwOnlineStatusBean>?> =
        swVarApi.swFuncOnlineStatus(SwOnlineStatusReq(userType, userIds).toJson().toRequestBody("application/json".toMediaType())).toNetState(swVarSession)
    suspend fun swFuncRelationListInfo(relationIds: List<String?>): SwNetState<Map<String, SwConversationStatusData>?> {
        val map = HashMap<String, Any?>()
        map["relationIds"] = relationIds
        return swVarApi.swFuncRelationListInfo(map.swFuncToRequestBody()).toNetState(swVarSession)
    }

    suspend fun swFuncChatBasic(swVarGroupId: String?): SwNetState<SwChatBasicBean?> =
        swVarApi.swFuncChatBasic(SwGroupUserInfoReq(swVarGroupId)).toNetState(swVarSession)
    suspend fun swFuncChatUnlockAlbum(unlockId: Int?): SwNetState<Any?> =
        swVarApi.swFuncChatUnlockAlbum(SwChatUnlockAlbum(unlockId)).toNetState(swVarSession)
    suspend fun swFuncUnlockSysAlbum(unlockId: String?): SwNetState<Any?> {
        val map = HashMap<String, Any?>()
        map["unlockId"] = unlockId
        return swVarApi.swFuncUnlockSysAlbum(map.swFuncToRequestBody()).toNetState(swVarSession)
    }

    suspend fun swFuncSendMessage(swVarRelationId: String?, @SwMsgType contentType: String, content: String?, swVarVideoCover: String? = ""): SwNetState<SwSendMessageBean?> =
        swVarApi.swFuncSendMessage(SwSendMsgReq(swVarRelationId, contentType, content, swVarVideoCover)).toNetState(swVarSession)

    suspend fun swFuncAlbums(@SwMediaType type: String): Response<SwBaseBean<List<SwPPABean>?>> =
        swVarApi.swFuncAlbums(SwQueryAlbumReq(type))

    suspend fun swFuncAddMedia(@SwMediaType type: String, url: String?, swVarVideoCover: String = "", swVarVideoSeconds: Long): SwNetState<SwPPABean?> =
        swVarApi.swFuncAddMedia(SwAddAlbumReq(type, url, swVarVideoCover, swVarVideoSeconds)).toNetState(swVarSession)

    suspend fun swFuncDeleteMedia(albumIds: List<String> = listOf()): SwNetState<Any?> =
        swVarApi.swFuncDeleteMedia(SwDeleteAlbumReq(albumIds)).toNetState(swVarSession)

    suspend fun swFuncUnlockMedia(swVarAlbumId: String?, albumIds: String?, swVarGroupId: String?, msgId: String?): SwNetState<SwUnlockBean?> =
        swVarApi.swFuncUnlockMedia(SwUnlockAlbumIdReq(swVarAlbumId, albumIds, swVarGroupId, msgId)).toNetState(swVarSession)

    suspend fun swFuncMyVisitor(): SwNetState<SwVisitorModel?> =
        swVarApi.swFuncMyVisitor().toNetState(swVarSession)

    suspend fun swFuncRelationListInfo(relationStatus: String): SwNetState<Map<String, SwRelationInfoModel>?> {
        val map = HashMap<String, Any?>()
        map["cRelationStatus"] = relationStatus
        return swVarApi.swFuncRelationList(map.swFuncToRequestBody()).toNetState(swVarSession)
    }


    suspend fun swFuncPpvPromote(): SwNetState<SwPPVPromoteBean?> =
        swVarApi.swFuncPpvPromote().toNetState(swVarSession)
    suspend fun swFuncRechargeInfo(@SwRechargeType rechargeType: String, vipPopup: String = "False"): SwNetState<SwRechargeProductBean?> =
        swVarApi.swFuncRechargeInfo(SwFormReq(rechargeType, vipPopup)).toNetState(swVarSession)

    suspend fun swFuncTimeLimitInfo(@SwRechargeType rechargeType: String): SwNetState<SwLimitPremiumModel?> {
        val map = HashMap<String, Any?>()
        map["tplType"] = rechargeType
        return swVarApi.swFuncTimeLimitInfo(map.swFuncToRequestBody()).toNetState(swVarSession)
    }

    suspend fun swFuncCreateOrder(payType: String, swVarProductId: String, swVarTplId: String, rechargeEntry: String, channelId: String, adid: String?, rechargeScenario: String? = null): SwNetState<SwOrderBean?> =
        swVarApi.swFuncCreateOrder(SwCreateOrderReq(payType, swVarProductId, swVarTplId, rechargeEntry, channelId, adid, rechargeScenario)).toNetState(swVarSession)

    suspend fun swFuncGooglePay(orderNo: String?, swVarProductId: String, orderId: String?, purchaseToken: String?): SwNetState<SwRechargePrivilegeBean?> =
        swVarApi.swFuncGooglePay(SwGoogleReq(orderNo, swVarProductId, orderId, purchaseToken)).toNetState(swVarSession)
    suspend fun swFuncSubGoogle(orderNo: String?, swVarProductId: String, orderId: String?, purchaseToken: String?): SwNetState<SwRechargePrivilegeBean?> =
        swVarApi.swFuncSubGoogle(SwGoogleReq(orderNo, swVarProductId, orderId, purchaseToken)).toNetState(swVarSession)

    suspend fun swFuncTestPay(bizId: String?): SwNetState<SwRechargePrivilegeBean?> =
        swVarApi.swFuncTestPay(SwBizIdReq(bizId)).toNetState(swVarSession)
    suspend fun swFuncPayFail(bizId: String?, orderId: String?, reason: String?): Response<SwBaseBean<Any?>> =
        swVarApi.swFuncPayFail(SwPayFailReq(bizId, orderId, reason))
    suspend fun swFuncRechargeStatus(bizId: String?): Response<SwBaseBean<SwRechargeStatusModel?>> =
        swVarApi.swFuncRechargeStatus(SwBizIdReq(bizId))

    suspend fun swFuncInstallInfo(
        gpsAdid: String? = null,
        adid: String? = null,
        network: String? = null
    ): Response<SwBaseBean<Any?>> {
        val map = HashMap<String, Any?>()
        gpsAdid?.let { map["gpsAdid"] = it }
        adid?.let { map["adid"] = it }
        network?.let { map["network"] = it }
        return swVarApi.swFuncInstallInfo(map.toJson().toRequestBody("application/json".toMediaType()))
    }
}