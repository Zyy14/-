package com.shallwe.domain.social

import android.app.Activity
import com.shallwe.data.db.SwSessionStore
import com.shallwe.data.pay.SwBillingGateway

import dev.zacsweers.metro.AppScope
import dev.zacsweers.metro.Inject
import dev.zacsweers.metro.SingleIn

@SingleIn(AppScope::class)
@Inject
class SwHomeUseCase(
    private val swVarRepository: SwSocialRepository,
) {
    suspend fun swFuncLoad(distance: Int = 100, minAge: Int = 18, maxAge: Int = 60, sexType: String? = null): SwHomeBundle =
        swVarRepository.swFuncLoadHome(distance, minAge, maxAge, sexType)
    fun swFuncToggleFavorite(userId: String) = swVarRepository.swFuncToggleFavorite(userId)
    suspend fun swFuncLike(card: SwPersonCard, busiSource: String = "Home") = swVarRepository.swFuncLike(card, busiSource)
    suspend fun swFuncPass(userId: String, busiSource: String = "Home") = swVarRepository.swFuncPass(userId, busiSource)
}

@SingleIn(AppScope::class)
@Inject
class SwProfileUseCase(
    private val swVarRepository: SwSocialRepository,
) {
    suspend fun swFuncLoad(): SwProfileSnapshot = swVarRepository.swFuncLoadProfile()
    suspend fun swFuncRename(nickname: String): SwActionResult = swVarRepository.swFuncUpdateNickname(nickname)
    suspend fun swFuncUpdateAvatar(path: String): SwActionResult = swVarRepository.swFuncUpdateAvatar(path)
    suspend fun swFuncSaveAbout(sign: String, tags: List<String>): SwActionResult = swVarRepository.swFuncUpdateAbout(sign, tags)
    suspend fun swFuncFeedback(details: String, email: String = ""): SwActionResult = swVarRepository.swFuncFeedback(details, email)
    suspend fun swFuncVisitors() = swVarRepository.swFuncVisitors()
    fun swFuncBlocked() = swVarRepository.swFuncBlocked()
    suspend fun swFuncDeleteNotice() = swVarRepository.swFuncDeleteNotice()
    suspend fun swFuncDeleteAccount() = swVarRepository.swFuncDeleteAccount()
    suspend fun swFuncSignOut() = swVarRepository.swFuncSignOut()
    suspend fun swFuncUpdate() = swVarRepository.swFuncAppUpdate()
    fun swFuncAcceptAgreement() = swVarRepository.swFuncAcceptAgreement()
    fun swFuncAgreementAccepted(): Boolean = swVarRepository.swFuncAgreementAccepted()
    suspend fun swFuncReportLocation(lat: String, lng: String, country: String, state: String, city: String, granted: Int) =
        swVarRepository.swFuncReportLocation(lat, lng, country, state, city, granted)
    suspend fun swFuncReportNotify(enabled: Boolean) = swVarRepository.swFuncReportNotify(enabled)
}

@SingleIn(AppScope::class)
@Inject
class SwLikesUseCase(
    private val swVarRepository: SwSocialRepository,
) {
    suspend fun swFuncLoad(likedByMe: Boolean): List<SwPersonCard> = swVarRepository.swFuncLoadLikes(likedByMe)
    suspend fun swFuncUnlock(card: SwPersonCard): SwActionResult = swVarRepository.swFuncUnlockLike(card)
    suspend fun swFuncProfile(): SwProfileSnapshot = swVarRepository.swFuncLoadProfile()
}

@SingleIn(AppScope::class)
@Inject
class SwChatUseCase(
    private val swVarRepository: SwSocialRepository,
) {
    suspend fun swFuncThreads(): List<SwThreadItem> = swVarRepository.swFuncLoadThreads()
    suspend fun swFuncOpen(relationId: String) = swVarRepository.swFuncLoadChat(relationId)
    suspend fun swFuncSend(relationId: String, userId: String, nickname: String, avatar: String, body: String) =
        swVarRepository.swFuncSendChat(relationId, userId, nickname, avatar, body)
    suspend fun swFuncSendMedia(relationId: String, userId: String, nickname: String, avatar: String, path: String, video: Boolean) =
        swVarRepository.swFuncSendMedia(relationId, userId, nickname, avatar, path, video)
    fun swFuncIncoming() = swVarRepository.swFuncIncoming()
    suspend fun swFuncLike(card: SwPersonCard, busiSource: String = "Home") = swVarRepository.swFuncLike(card, busiSource)
    suspend fun swFuncPass(userId: String, busiSource: String = "Home") = swVarRepository.swFuncPass(userId, busiSource)
    suspend fun swFuncDetail(userId: String) = swVarRepository.swFuncLoadDetail(userId)
    suspend fun swFuncIsMatched(userId: String) = swVarRepository.swFuncIsMatched(userId)
    suspend fun swFuncFlash(card: SwPersonCard, source: String, firstMsg: String) = swVarRepository.swFuncFlash(card, source, firstMsg)
    suspend fun swFuncProfile(): SwProfileSnapshot = swVarRepository.swFuncLoadProfile()
    suspend fun swFuncReportReasons() = swVarRepository.swFuncReportReasons()
    suspend fun swFuncReport(userId: String, types: List<String>, detail: String) = swVarRepository.swFuncReport(userId, types, detail)
    suspend fun swFuncBlock(userId: String, relationId: String = "", nickname: String = "", avatar: String = "") = swVarRepository.swFuncBlock(userId, relationId, nickname, avatar)
    fun swFuncBlocked() = swVarRepository.swFuncBlocked()
}

@SingleIn(AppScope::class)
@Inject
class SwPayUseCase(
    private val swVarRepository: SwSocialRepository,
    private val swVarBilling: SwBillingGateway,
    private val swVarSession: SwSessionStore,
) {
    suspend fun swFuncOffers(rechargeType: String): List<SwProductOffer> = swVarRepository.swFuncLoadOffers(rechargeType)
    suspend fun swFuncCatalog(rechargeType: String) = swVarRepository.swFuncLoadCatalog(rechargeType)
    suspend fun swFuncWebPay(offer: SwProductOffer, rechargeType: String, entry: String, scenario: String, channelId: String, payType: String) =
        swVarRepository.swFuncWebPay(offer, rechargeType, entry, scenario, channelId, payType)

    suspend fun swFuncBuy(
        activity: Activity,
        offer: SwProductOffer,
        rechargeType: String,
        entry: String,
        scenario: String,
    ): SwActionResult {
        return swVarBilling.swFuncBuy(
            activity = activity,
            productId = offer.swVarProductId,
            tplId = offer.swVarTplId,
            rechargeType = rechargeType,
            entry = entry,
            scenario = scenario,
            accountId = swVarSession.swFuncCurrent()?.swVarUserId?.toString().orEmpty(),
        )
    }
}
