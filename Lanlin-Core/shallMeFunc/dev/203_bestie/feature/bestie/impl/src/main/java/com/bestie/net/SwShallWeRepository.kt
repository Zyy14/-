package com.bestie.net

import com.bestie.net.model.SwBannerModel
import com.bestie.net.model.SwBaseBean
import com.bestie.net.model.SwCardBean
import com.bestie.net.model.SwCardInfoBean
import com.bestie.net.model.SwChatBasicBean
import com.bestie.net.model.SwConfigInfoBean
import com.bestie.net.model.SwConversationStatusData
import com.bestie.net.model.SwDestroyCheckBean
import com.bestie.net.model.SwGiftPanelModel
import com.bestie.net.model.SwLabelModel
import com.bestie.net.model.SwLimitPremiumModel
import com.bestie.net.model.SwLookingForBean
import com.bestie.net.model.SwOccupationBean
import com.bestie.net.model.SwOnlineBean
import com.bestie.net.model.SwOnlineStatusBean
import com.bestie.net.model.SwOrderBean
import com.bestie.net.model.SwOssBean
import com.bestie.net.model.SwPPABean
import com.bestie.net.model.SwPPVPromoteBean
import com.bestie.net.model.SwPopupInfoModel
import com.bestie.net.model.SwRechargePrivilegeBean
import com.bestie.net.model.SwRechargeProductBean
import com.bestie.net.model.SwRechargeStatusModel
import com.bestie.net.model.SwRelationInfoModel
import com.bestie.net.model.SwReportBean
import com.bestie.net.model.SwSendMessageBean
import com.bestie.net.model.SwSignInBean
import com.bestie.net.model.SwSocialCardBean
import com.bestie.net.model.SwipeBean
import com.bestie.net.model.SwUnlockBean
import com.bestie.net.model.SwUserInfoBean
import com.bestie.net.model.SwVersionBean
import com.bestie.net.model.SwVisitorModel
import com.bestie.net.model.SwWlmListBean
import com.bestie.net.model.req.SwAddAlbumReq
import com.bestie.net.model.req.SwAliveReq
import com.bestie.net.model.req.SwBizIdReq
import com.bestie.net.model.req.SwChatUnlockAlbum
import com.bestie.net.model.req.SwCreateOrderReq
import com.bestie.net.model.req.SwDeleteAlbumReq
import com.bestie.net.model.req.SwFeedbackReq
import com.bestie.net.model.req.SwFormReq
import com.bestie.net.model.req.SwFriendReq
import com.bestie.net.model.req.SwGoogleReq
import com.bestie.net.model.req.SwGroupUserInfoReq
import com.bestie.net.model.req.SwLocationReq
import com.bestie.net.model.req.SwMyUserRequest
import com.bestie.net.model.req.SwOnlineStatusReq
import com.bestie.net.model.req.SwPageReq
import com.bestie.net.model.req.SwPayFailReq
import com.bestie.net.model.req.SwQueryAlbumReq
import com.bestie.net.model.req.SwRateReq
import com.bestie.net.model.req.SwReportReq
import com.bestie.net.model.req.SwSendMsgReq
import com.bestie.net.model.req.SwSignInReq
import com.bestie.net.model.req.SwSocialCardReq
import com.bestie.net.model.req.SwipeReq
import com.bestie.net.model.req.SwUnlockAlbumIdReq
import com.bestie.net.model.req.SwUpdateSettingReq
import com.bestie.net.model.req.SwUserReq
import com.bestie.net.ext.SwMediaType
import com.bestie.net.ext.SwMsgType
import com.bestie.net.ext.SwRechargeType
import com.bestie.net.ext.SwSignInType
import com.bestie.net.ext.toJson
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import retrofit2.Response


class SwShallWeRepository(
    private val api: SwShallWeApi,
    private val session: com.bestie.data.db.SwSessionStore,
) {

    fun Map<String, Any?>.swFuncToRequestBody(): RequestBody {
        return this.toJson().toRequestBody("application/json".toMediaType())
    }

    suspend fun swFuncPostData(url: String?, map: Map<Any?, Any?>): SwNetState<Any?> {
        return api.swFuncPostData(url, map.toJson().toRequestBody("application/json".toMediaType())).toNetState(session)
    }

    suspend fun swFuncGiftPanel(): SwNetState<SwGiftPanelModel?> = api.swFuncGiftPanel().toNetState(session)

    suspend fun swFuncBanners(bannerType: String = "RelationBanner"): SwNetState<List<SwBannerModel>?> {
        val params = HashMap<String, Any?>()
        params["bannerType"] = bannerType
        return api.swFuncBanners(params.swFuncToRequestBody()).toNetState(session)
    }

    suspend fun swFuncPopupInfo(): SwNetState<SwPopupInfoModel?> {
        val params = HashMap<String, Any?>()
        return api.swFuncPopupInfo(params.swFuncToRequestBody()).toNetState(session)
    }

    suspend fun swFuncHomeInfo(): SwNetState<SwSocialCardBean?> {
        return api.swFuncHomeInfo().toNetState(session)
    }

    suspend fun swFuncEventTrack(userId: String, logs: List<Map<String, Any?>>): Response<SwBaseBean<Any?>> {
        val params = mutableMapOf<String, Any?>()
        params["userId"] = userId
        params["events"] = logs
        return api.swFuncEventTrack(params.swFuncToRequestBody())
    }

    suspend fun swFuncConfigInfo(): Response<SwBaseBean<SwConfigInfoBean?>> = api.swFuncConfigInfo()

    suspend fun swFuncUserRate(busiSource: String, level: Int, channel: String = "AppRate"): SwNetState<Any?> =
        api.swFuncUserRate(SwRateReq(busiSource, channel, level)).toNetState(session)

    suspend fun swFuncOnline(): SwNetState<SwOnlineBean?> = api.swFuncOnline().toNetState(session)

    suspend fun swFuncAlive(onlineId: String?, background: String): Response<SwBaseBean<Any?>> =
        api.swFuncAlive(SwAliveReq(onlineId, background))

    suspend fun swFuncNewVersion(): SwNetState<SwVersionBean?> =
        api.swFuncNewVersion("{}".toRequestBody("application/json".toMediaType())).toNetState(session)

    suspend fun swFuncUpdateLocation(
        lat: String,
        lng: String,
        country: String?,
        state: String?,
        city: String?,
        granted: Int
    ): Response<SwBaseBean<Any?>> = api.swFuncUpdateLocation(
        SwLocationReq(lat, lng, country, state, city, granted)
    )

    suspend fun swFuncUpdateSetting(settingType: String, setValue: String): Response<SwBaseBean<Any?>> =
        api.swFuncUpdateSetting(SwUpdateSettingReq(setValue, settingType))

    suspend fun swFuncOssAuth(): Response<SwBaseBean<SwOssBean>> = api.swFuncOssAuth()

    suspend fun swFuncInitTag2(tagType: String): Response<SwBaseBean<List<SwLabelModel>?>> = api.swFuncInitTag2(mapOf("tagType" to tagType).swFuncToRequestBody())

    suspend fun swFuncInitOccupation(): Response<SwBaseBean<List<SwOccupationBean>?>> =
        api.swFuncInitOccupation()

    suspend fun swFuncInitLookingFor(): Response<SwBaseBean<List<SwLookingForBean>?>> =
        api.swFuncInitLookingFor()

    suspend fun swFuncInitReportType(): SwNetState<List<SwReportBean>?> =
        api.swFuncInitReportType().toNetState(session)


    suspend fun swFuncSigIn(
        @SwSignInType loginType: String,
        mobile: String = "",
        code: String = "",
        googleCode: String? = "",
        email: String? = "",
        password: String? = "",
        adid: String? = "",
    ): SwNetState<SwSignInBean?> =
        api.swFuncSigIn(
            SwSignInReq(
                loginType,
                swVarMobile = mobile,
                swVarCode = code,
                swVarGoogleCode = googleCode,
                swVarEmail = email,
                swVarPassword = password,
                swVarAdid = adid,
            )
        ).toNetState(session)

    suspend fun swFuncSignOut(): SwNetState<Any?> = api.swFuncSignOut().toNetState(session)

    suspend fun swFuncMyInfo(ratePopup: String = "False"): SwNetState<SwUserInfoBean?> = api.swFuncMyInfo(SwMyUserRequest(ratePopup)).toNetState(session)

    suspend fun swFuncUserHomePage(userId: String?): SwNetState<SwUserInfoBean?> =
        api.swFuncUserHomePage(SwUserReq(userId)).toNetState(session)

    suspend fun swFuncUserDataInfo(): SwNetState<SwUserInfoBean?> =
        api.swFuncUserDataInfo().toNetState(session)

    suspend fun swFuncUpdateUserInfo(
        nickname: String? = null,// 用户昵称(长度限制：1-30)
        birthday: String? = null,
        mySign: String? = null,// 个性签名(长度限制：1-200)
        headPic: String? = null,
        height: String? = null,
        weight: String? = null,
        hometown: String? = null,
        profession: String? = null,// 职业
        hobbyTags: List<String?> = listOf(),// 爱好标签
        socialAim: String? = null,// 交友目的
        coverPics: List<String?>? = null,// 用户封面照片
        sex: String? = null,
        turnOnsTags: List<String?>? = null,
    ): SwNetState<Any?> {
        val map = HashMap<String, Any>()
        try {
            if (nickname?.isNotEmpty() == true)
                map["nickname"] = nickname
            if (birthday?.isNotEmpty() == true)
                map["birthday"] = birthday
            if (mySign?.isNotEmpty() == true)
                map["mySign"] = mySign
            if (headPic?.isNotEmpty() == true)
                map["headPic"] = headPic
            if (height?.isNotEmpty() == true)
                map["height"] = height
            if (weight?.isNotEmpty() == true)
                map["weight"] = weight
            if (hometown?.isNotEmpty() == true)
                map["hometown"] = hometown
            if (profession?.isNotEmpty() == true)
                map["profession"] = profession
            if (hobbyTags.isNotEmpty())
                map["hobbyTags"] = hobbyTags
            if (socialAim?.isNotEmpty() == true)
                map["socialAim"] = socialAim
            if (coverPics != null)
                map["coverPics"] = coverPics
            if (sex?.isNotEmpty() == true)
                map["sex"] = sex
            if (turnOnsTags != null)
                map["turnOnsTags"] = turnOnsTags
        } catch (e: Exception) {
        }
        return api.swFuncUpdateUserInfo(map.toJson().toRequestBody("application/json".toMediaType())).toNetState(session)
    }

    suspend fun swFuncReport(friendId: String?, reportType: List<String>, detail: String, pics: List<String> = listOf()): SwNetState<Any?> =
        api.swFuncReport(SwReportReq(friendId, reportType, detail, pics)).toNetState(session)

    suspend fun swFuncFeedback(details: String, email: String = ""): SwNetState<Any?> =
        api.swFuncFeedback(SwFeedbackReq(details, email)).toNetState(session)

    suspend fun swFuncDestroyCheck(): SwNetState<SwDestroyCheckBean?> = api.swFuncDestroyCheck().toNetState(session)

    suspend fun swFuncDestroyAccount(): SwNetState<Any?> {
        val body = mapOf(Pair("otherReason", "destroy account")).toJson()
        return api.swFuncDestroyAccount(body.toRequestBody("application/json".toMediaType())).toNetState(session)
    }


    suspend fun swFuncCards(
        distance: Int,
        minAge: Int,
        maxAge: Int,
        sexType: String?,
        hobbyTags: List<String?>? = listOf()
    ): SwNetState<SwCardBean?> =
        api.swFuncCards(SwSocialCardReq(distance, minAge, maxAge, sexType, hobbyTags)).toNetState(session)

    suspend fun swFuncCardInfo(): SwNetState<SwCardInfoBean?> =
        api.swFuncCardInfo().toNetState(session)


    suspend fun swFuncFlashChat(friendId: String?, busiSource: String?, actionType: String?, firstMsg: String = ""): SwNetState<SwipeBean?> {
        val params = mutableMapOf<String, Any?>()
        params["friendId"] = friendId
        params["busiSource"] = busiSource
        params["actionType"] = actionType
        if (firstMsg.isNotEmpty()){
            params["firstMsg"] = firstMsg
        }
        return api.swFuncFlashChat(params.swFuncToRequestBody()).toNetState(session)
    }

    suspend fun swFuncLeft(friendId: String?, busiSource: String?, actionType: String?): SwNetState<SwipeBean?> =
        api.swFuncLeft(SwipeReq(friendId, busiSource, actionType)).toNetState(session)

    suspend fun swFuncRight(friendId: String?, busiSource: String?, actionType: String?): SwNetState<SwipeBean?> =
        api.swFuncRight(SwipeReq(friendId, busiSource, actionType)).toNetState(session)

    suspend fun swFuncWlmPage(offset: Int, limit: Int): SwNetState<SwWlmListBean?> =
        api.swFuncWlmPage(SwPageReq(offset, limit)).toNetState(session)

    suspend fun swFuncWlmLiked(offset: Int, limit: Int): SwNetState<SwWlmListBean?> =
        api.swFuncWlmLiked(SwPageReq(offset, limit)).toNetState(session)

    suspend fun swFuncUnlockWlm(friendId: String, busiSource: String? = "", actionType: String? = ""): SwNetState<SwipeBean?> =
        api.swFuncUnlockWlm(SwipeReq(friendId, busiSource, actionType)).toNetState(session)

    suspend fun swFuncAddBlack(friendId: String?): SwNetState<Any?> =
        api.swFuncAddBlack(SwFriendReq(friendId)).toNetState(session)

    suspend fun swFuncOnlineStatus(userType: String?, userIds: List<Long?>): SwNetState<Map<String, SwOnlineStatusBean>?> =
        api.swFuncOnlineStatus(SwOnlineStatusReq(userType, userIds).toJson().toRequestBody("application/json".toMediaType())).toNetState(session)
    suspend fun swFuncRelationListInfo(relationIds: List<String?>): SwNetState<Map<String, SwConversationStatusData>?> {
        val map = HashMap<String, Any?>()
        map["relationIds"] = relationIds
        return api.swFuncRelationListInfo(map.swFuncToRequestBody()).toNetState(session)
    }

    suspend fun swFuncChatBasic(groupId: String?): SwNetState<SwChatBasicBean?> =
        api.swFuncChatBasic(SwGroupUserInfoReq(groupId)).toNetState(session)
    suspend fun swFuncChatUnlockAlbum(unlockId: Int?): SwNetState<Any?> =
        api.swFuncChatUnlockAlbum(SwChatUnlockAlbum(unlockId)).toNetState(session)
    suspend fun swFuncUnlockSysAlbum(unlockId: String?): SwNetState<Any?> {
        val map = HashMap<String, Any?>()
        map["unlockId"] = unlockId
        return api.swFuncUnlockSysAlbum(map.swFuncToRequestBody()).toNetState(session)
    }

    suspend fun swFuncSendMessage(relationId: String?, @SwMsgType contentType: String, content: String?, videoCover: String? = ""): SwNetState<SwSendMessageBean?> =
        api.swFuncSendMessage(SwSendMsgReq(relationId, contentType, content, videoCover)).toNetState(session)

    suspend fun swFuncAlbums(@SwMediaType type: String): Response<SwBaseBean<List<SwPPABean>?>> =
        api.swFuncAlbums(SwQueryAlbumReq(type))

    suspend fun swFuncAddMedia(@SwMediaType type: String, url: String?, videoCover: String = "", videoSeconds: Long): SwNetState<SwPPABean?> =
        api.swFuncAddMedia(SwAddAlbumReq(type, url, videoCover, videoSeconds)).toNetState(session)

    suspend fun swFuncDeleteMedia(albumIds: List<String> = listOf()): SwNetState<Any?> =
        api.swFuncDeleteMedia(SwDeleteAlbumReq(albumIds)).toNetState(session)

    suspend fun swFuncUnlockMedia(albumId: String?, albumIds: String?, groupId: String?, msgId: String?): SwNetState<SwUnlockBean?> =
        api.swFuncUnlockMedia(SwUnlockAlbumIdReq(albumId, albumIds, groupId, msgId)).toNetState(session)

    suspend fun swFuncMyVisitor(): SwNetState<SwVisitorModel?> =
        api.swFuncMyVisitor().toNetState(session)

    suspend fun swFuncRelationListInfo(relationStatus: String): SwNetState<Map<String, SwRelationInfoModel>?> {
        val map = HashMap<String, Any?>()
        map["cRelationStatus"] = relationStatus
        return api.swFuncRelationList(map.swFuncToRequestBody()).toNetState(session)
    }


    suspend fun swFuncPpvPromote(): SwNetState<SwPPVPromoteBean?> =
        api.swFuncPpvPromote().toNetState(session)
    suspend fun swFuncRechargeInfo(@SwRechargeType rechargeType: String, vipPopup: String = "False"): SwNetState<SwRechargeProductBean?> =
        api.swFuncRechargeInfo(SwFormReq(rechargeType, vipPopup)).toNetState(session)

    suspend fun swFuncTimeLimitInfo(@SwRechargeType rechargeType: String): SwNetState<SwLimitPremiumModel?> {
        val map = HashMap<String, Any?>()
        map["tplType"] = rechargeType
        return api.swFuncTimeLimitInfo(map.swFuncToRequestBody()).toNetState(session)
    }

    suspend fun swFuncCreateOrder(payType: String, productId: String, tplId: String, rechargeEntry: String, channelId: String, adid: String?, rechargeScenario: String? = null): SwNetState<SwOrderBean?> =
        api.swFuncCreateOrder(SwCreateOrderReq(payType, productId, tplId, "MyInfo", channelId, adid, rechargeScenario)).toNetState(session)

    suspend fun swFuncGooglePay(orderNo: String?, productId: String, orderId: String?, purchaseToken: String?): SwNetState<SwRechargePrivilegeBean?> =
        api.swFuncGooglePay(SwGoogleReq(orderNo, productId, orderId, purchaseToken)).toNetState(session)
    suspend fun swFuncSubGoogle(orderNo: String?, productId: String, orderId: String?, purchaseToken: String?): SwNetState<SwRechargePrivilegeBean?> =
        api.swFuncSubGoogle(SwGoogleReq(orderNo, productId, orderId, purchaseToken)).toNetState(session)

    suspend fun swFuncTestPay(bizId: String?): SwNetState<SwRechargePrivilegeBean?> =
        api.swFuncTestPay(SwBizIdReq(bizId)).toNetState(session)
    suspend fun swFuncPayFail(bizId: String?, orderId: String?, reason: String?): Response<SwBaseBean<Any?>> =
        api.swFuncPayFail(SwPayFailReq(bizId, orderId, reason))
    suspend fun swFuncRechargeStatus(bizId: String?): Response<SwBaseBean<SwRechargeStatusModel?>> =
        api.swFuncRechargeStatus(SwBizIdReq(bizId))

    suspend fun swFuncInstallInfo(
        gpsAdid: String? = null,
        adid: String? = null,
        network: String? = null
    ): Response<SwBaseBean<Any?>> {
        val map = HashMap<String, Any?>()
        gpsAdid?.let { map["gpsAdid"] = it }
        adid?.let { map["adid"] = it }
        network?.let { map["network"] = it }
        return api.swFuncInstallInfo(map.toJson().toRequestBody("application/json".toMediaType()))
    }
}