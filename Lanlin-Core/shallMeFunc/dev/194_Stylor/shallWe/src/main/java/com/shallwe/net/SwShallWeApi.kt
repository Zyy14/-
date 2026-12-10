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
import okhttp3.RequestBody
import retrofit2.Response
import retrofit2.http.Body
import retrofit2.http.POST
import retrofit2.http.Path


interface SwShallWeApi {

    @POST("{path}")
    suspend fun swFuncPostData(@Path(value = "path", encoded = true) url: String?, @Body body: RequestBody): Response<SwBaseBean<Any?>>

    @POST("/soc/friend/chat/giftPanel")
    suspend fun swFuncGiftPanel():Response<SwBaseBean<SwGiftPanelModel?>>

    @POST("/usr/info/popupInfo")
    suspend fun swFuncPopupInfo(@Body body: RequestBody): Response<SwBaseBean<SwPopupInfoModel?>>
    @POST("/usr/task/v2/banners")
    suspend fun swFuncBanners(@Body body: RequestBody): Response<SwBaseBean<List<SwBannerModel>?>>
    @POST("/soc/home/info")
    suspend fun swFuncHomeInfo(): Response<SwBaseBean<SwSocialCardBean?>>

    @POST("log/eventTrack")
    suspend fun swFuncEventTrack(@Body request: RequestBody): Response<SwBaseBean<Any?>>
    @POST("/usr/app/configInfo")
    suspend fun swFuncConfigInfo(): Response<SwBaseBean<SwConfigInfoBean?>>
    @POST("/usr/userRate/add")
    suspend fun swFuncUserRate(@Body request: SwRateReq): Response<SwBaseBean<Any?>>

    @POST("/usr/app/online")
    suspend fun swFuncOnline(): Response<SwBaseBean<SwOnlineBean?>>
    @POST("/usr/app/alive")
    suspend fun swFuncAlive(@Body request: SwAliveReq): Response<SwBaseBean<Any?>>
    @POST("/usr/app/findNews")
    suspend fun swFuncNewVersion(@Body body: RequestBody): Response<SwBaseBean<SwVersionBean?>>
    @POST("/usr/update/saveLocation")
    suspend fun swFuncUpdateLocation(@Body request: SwLocationReq): Response<SwBaseBean<Any?>>
    @POST("/usr/update/updateSetting")
    suspend fun swFuncUpdateSetting(@Body request: SwUpdateSettingReq): Response<SwBaseBean<Any?>>
    @POST("/usr/app/ossAuth")
    suspend fun swFuncOssAuth(): Response<SwBaseBean<SwOssBean>>
    @POST("/usr/update/initTag2")
    suspend fun swFuncInitTag2(@Body body: RequestBody): Response<SwBaseBean<List<SwLabelModel>?>>
    @POST("/usr/update/initProfession")
    suspend fun swFuncInitOccupation(): Response<SwBaseBean<List<SwOccupationBean>?>>
    @POST("/usr/update/initSocialAim")
    suspend fun swFuncInitLookingFor(): Response<SwBaseBean<List<SwLookingForBean>?>>
    @POST("/usr/opt/reportType")
    suspend fun swFuncInitReportType(): Response<SwBaseBean<List<SwReportBean>?>>

    @POST("/usr/acct/login")
    suspend fun swFuncSigIn(@Body request: SwSignInReq): Response<SwBaseBean<SwSignInBean?>>
    @POST("/usr/acct/logout")
    suspend fun swFuncSignOut(): Response<SwBaseBean<Any?>>
    @POST("/usr/info/myInfo2")
    suspend fun swFuncMyInfo(@Body request: SwMyUserRequest): Response<SwBaseBean<SwUserInfoBean?>>
    @POST("/usr/info/dataInfo")
    suspend fun swFuncUserDataInfo(): Response<SwBaseBean<SwUserInfoBean?>>
    @POST("/usr/info/homePage")
    suspend fun swFuncUserHomePage(@Body request: SwUserReq): Response<SwBaseBean<SwUserInfoBean?>>
    @POST("/usr/update/userInfo")
    suspend fun swFuncUpdateUserInfo(@Body body: RequestBody): Response<SwBaseBean<Any?>>
    @POST("/usr/opt/report")
    suspend fun swFuncReport(@Body request: SwReportReq): Response<SwBaseBean<Any?>>
    @POST("/usr/feedback/add")
    suspend fun swFuncFeedback(@Body request: SwFeedbackReq): Response<SwBaseBean<Any?>>
    @POST("/usr/acct/destroyCheck")
    suspend fun swFuncDestroyCheck(): Response<SwBaseBean<SwDestroyCheckBean?>>
    @POST("/usr/acct/destroyAcct")
    suspend fun swFuncDestroyAccount(@Body body: RequestBody): Response<SwBaseBean<Any?>>

    @POST("/soc/home/card")
    suspend fun swFuncCards(@Body request: SwSocialCardReq): Response<SwBaseBean<SwCardBean?>>
    @POST("/soc/home/info")
    suspend fun swFuncCardInfo(): Response<SwBaseBean<SwCardInfoBean?>>
    @POST("/soc/home/flashChat")
    suspend fun swFuncFlashChat(@Body request: RequestBody): Response<SwBaseBean<SwSwipeBean?>>
    @POST("/soc/home/left")
    suspend fun swFuncLeft(@Body request: SwSwipeReq): Response<SwBaseBean<SwSwipeBean?>>
    @POST("/soc/home/right")
    suspend fun swFuncRight(@Body request: SwSwipeReq): Response<SwBaseBean<SwSwipeBean?>>
    @POST("/soc/home/wlmPage")
    suspend fun swFuncWlmPage(@Body request: SwPageReq): Response<SwBaseBean<SwWlmListBean?>>
    @POST("/soc/home/liked")
    suspend fun swFuncWlmLiked(@Body request: SwPageReq): Response<SwBaseBean<SwWlmListBean?>>
    @POST("/soc/home/unlockWlm")
    suspend fun swFuncUnlockWlm(@Body request: SwSwipeReq): Response<SwBaseBean<SwSwipeBean?>>
    @POST("/usr/info/onlineStatus")
    suspend fun swFuncOnlineStatus(@Body request: RequestBody): Response<SwBaseBean<Map<String, SwOnlineStatusBean>?>>
    @POST("/soc/friend/relation/relationListInfo")
    suspend fun swFuncRelationListInfo(@Body param: RequestBody): Response<SwBaseBean<Map<String, SwConversationStatusData>>>
    @POST("/soc/friend/chat/basic")
    suspend fun swFuncChatBasic(@Body request: SwGroupUserInfoReq): Response<SwBaseBean<SwChatBasicBean?>>
    @POST("/soc/friend/chat/unlockAlbum")
    suspend fun swFuncChatUnlockAlbum(@Body request: SwChatUnlockAlbum): Response<SwBaseBean<Any?>>
    @POST("/soc/friend/chat/unlockAlbum")
    suspend fun swFuncUnlockSysAlbum(@Body body: RequestBody): Response<SwBaseBean<Any?>>
    @POST("/soc/friend/chat/sendMsg")
    suspend fun swFuncSendMessage(@Body request: SwSendMsgReq): Response<SwBaseBean<SwSendMessageBean?>>
    @POST("/soc/friend/relation/black")
    suspend fun swFuncAddBlack(@Body request: SwFriendReq): Response<SwBaseBean<Any?>>
    @POST("/soc/album/query")
    suspend fun swFuncAlbums(@Body request: SwQueryAlbumReq): Response<SwBaseBean<List<SwPPABean>?>>
    @POST("/soc/album/add")
    suspend fun swFuncAddMedia(@Body request: SwAddAlbumReq): Response<SwBaseBean<SwPPABean?>>
    @POST("/soc/album/delete")
    suspend fun swFuncDeleteMedia(@Body request: SwDeleteAlbumReq): Response<SwBaseBean<Any?>>
    @POST("/soc/album/unlockV2")
    suspend fun swFuncUnlockMedia(@Body request: SwUnlockAlbumIdReq): Response<SwBaseBean<SwUnlockBean?>>
    @POST("/soc/home/myVisitor")
    suspend fun swFuncMyVisitor():Response<SwBaseBean<SwVisitorModel>>
    @POST("/soc/friend/relation/cRelationStatusInfo")
    suspend fun swFuncRelationList(@Body request: RequestBody): Response<SwBaseBean<Map<String, SwRelationInfoModel>?>>

    @POST("/acc/wallet/recharge/timeLimitInfo")
    suspend fun swFuncTimeLimitInfo(@Body body: RequestBody): Response<SwBaseBean<SwLimitPremiumModel?>>
    @POST("/acc/wallet/recharge/ppvPromote")
    suspend fun swFuncPpvPromote(): Response<SwBaseBean<SwPPVPromoteBean?>>
    @POST("/acc/wallet/recharge/info")
    suspend fun swFuncRechargeInfo(@Body request: SwFormReq): Response<SwBaseBean<SwRechargeProductBean?>>
    @POST("/acc/wallet/recharge/order")
    suspend fun swFuncCreateOrder(@Body request: SwCreateOrderReq): Response<SwBaseBean<SwOrderBean?>>
    @POST("/acc/wallet/recharge/google")
    suspend fun swFuncGooglePay(@Body request: SwGoogleReq): Response<SwBaseBean<SwRechargePrivilegeBean?>>
    @POST("/acc/wallet/recharge/googleConfirm")
    suspend fun swFuncSubGoogle(@Body request: SwGoogleReq): Response<SwBaseBean<SwRechargePrivilegeBean?>>
    @POST("/acc/wallet/recharge/test")
    suspend fun swFuncTestPay(@Body request: SwBizIdReq): Response<SwBaseBean<SwRechargePrivilegeBean?>>
    @POST("/acc/wallet/recharge/payFail")
    suspend fun swFuncPayFail(@Body request: SwPayFailReq): Response<SwBaseBean<Any?>>
    @POST("/usr/app/installInfo")
    suspend fun swFuncInstallInfo(@Body body: RequestBody): Response<SwBaseBean<Any?>>
    @POST("/acc/wallet/recharge/getRechargeStatus")
    suspend fun swFuncRechargeStatus(@Body request: SwBizIdReq): Response<SwBaseBean<SwRechargeStatusModel?>>
}