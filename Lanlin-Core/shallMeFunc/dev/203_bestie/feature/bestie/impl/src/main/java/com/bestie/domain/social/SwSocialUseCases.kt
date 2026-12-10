package com.bestie.domain.social

import android.app.Activity
import com.bestie.data.db.SwSessionStore
import com.bestie.data.pay.SwBillingGateway


class SwHomeUseCase(
    private val repository: SwSocialRepository,
) {
    suspend fun swFuncLoad(distance: Int = 100, minAge: Int = 18, maxAge: Int = 60, sexType: String? = null): SwHomeBundle =
        repository.swFuncLoadHome(distance, minAge, maxAge, sexType)
    fun swFuncToggleFavorite(userId: String) = repository.swFuncToggleFavorite(userId)
}

class SwProfileUseCase(
    private val repository: SwSocialRepository,
) {
    suspend fun swFuncLoad(): SwProfileSnapshot = repository.swFuncLoadProfile()
    suspend fun swFuncRename(nickname: String): SwActionResult = repository.swFuncUpdateNickname(nickname)
    suspend fun swFuncUpdateAvatar(path: String): SwActionResult = repository.swFuncUpdateAvatar(path)
    suspend fun swFuncSaveAbout(sign: String, tags: List<String>): SwActionResult = repository.swFuncUpdateAbout(sign, tags)
    suspend fun swFuncFeedback(details: String, email: String = ""): SwActionResult = repository.swFuncFeedback(details, email)
    suspend fun swFuncVisitors() = repository.swFuncVisitors()
    suspend fun swFuncDeleteNotice() = repository.swFuncDeleteNotice()
    suspend fun swFuncDeleteAccount() = repository.swFuncDeleteAccount()
    suspend fun swFuncSignOut() = repository.swFuncSignOut()
    suspend fun swFuncUpdate() = repository.swFuncAppUpdate()
    fun swFuncAcceptAgreement() = repository.swFuncAcceptAgreement()
    fun swFuncAgreementAccepted(): Boolean = repository.swFuncAgreementAccepted()
    suspend fun swFuncReportLocation(lat: String, lng: String, country: String, state: String, city: String, granted: Int) =
        repository.swFuncReportLocation(lat, lng, country, state, city, granted)
    suspend fun swFuncReportNotify(enabled: Boolean) = repository.swFuncReportNotify(enabled)
}

class SwLikesUseCase(
    private val repository: SwSocialRepository,
) {
    suspend fun swFuncLoad(likedByMe: Boolean): List<SwPersonCard> = repository.swFuncLoadLikes(likedByMe)
    suspend fun swFuncUnlock(card: SwPersonCard): SwActionResult = repository.swFuncUnlockLike(card)
    suspend fun swFuncProfile(): SwProfileSnapshot = repository.swFuncLoadProfile()
}

class SwChatUseCase(
    private val repository: SwSocialRepository,
) {
    suspend fun swFuncThreads(): List<SwThreadItem> = repository.swFuncLoadThreads()
    suspend fun swFuncOpen(relationId: String) = repository.swFuncLoadChat(relationId)
    suspend fun swFuncSend(relationId: String, userId: String, nickname: String, avatar: String, body: String) =
        repository.swFuncSendChat(relationId, userId, nickname, avatar, body)
    suspend fun swFuncSendMedia(relationId: String, userId: String, nickname: String, avatar: String, path: String, video: Boolean) =
        repository.swFuncSendMedia(relationId, userId, nickname, avatar, path, video)
    fun swFuncIncoming() = repository.swFuncIncoming()
    suspend fun swFuncPass(userId: String) = repository.swFuncPass(userId)
    suspend fun swFuncLike(card: SwPersonCard) = repository.swFuncLike(card)
    suspend fun swFuncDetail(userId: String) = repository.swFuncLoadDetail(userId)
    suspend fun swFuncFlash(card: SwPersonCard, source: String, firstMsg: String) = repository.swFuncFlash(card, source, firstMsg)
    suspend fun swFuncProfile(): SwProfileSnapshot = repository.swFuncLoadProfile()
    suspend fun swFuncReportReasons() = repository.swFuncReportReasons()
    suspend fun swFuncReport(userId: String, types: List<String>, detail: String) = repository.swFuncReport(userId, types, detail)
    suspend fun swFuncBlock(userId: String) = repository.swFuncBlock(userId)
}

class SwPayUseCase(
    private val repository: SwSocialRepository,
    private val billing: SwBillingGateway,
    private val session: SwSessionStore,
) {
    suspend fun swFuncOffers(rechargeType: String): List<SwProductOffer> = repository.swFuncLoadOffers(rechargeType)
    suspend fun swFuncCatalog(rechargeType: String) = repository.swFuncLoadCatalog(rechargeType)
    suspend fun swFuncWebPay(offer: SwProductOffer, rechargeType: String, entry: String, scenario: String, channelId: String, payType: String) =
        repository.swFuncWebPay(offer, rechargeType, entry, scenario, channelId, payType)

    suspend fun swFuncBuy(
        activity: Activity,
        offer: SwProductOffer,
        rechargeType: String,
        entry: String,
        scenario: String,
    ): SwActionResult {
        return billing.swFuncBuy(
            activity = activity,
            productId = offer.swVarProductId,
            tplId = offer.swVarTplId,
            rechargeType = rechargeType,
            entry = entry,
            scenario = scenario,
            accountId = session.swFuncCurrent()?.swVarUserId?.toString().orEmpty(),
        )
    }
}
