package com.whispr.domain.social

import kotlinx.coroutines.flow.Flow

interface SwSocialRepository {
    suspend fun swFuncLoadHome(distance: Int = 100, minAge: Int = 18, maxAge: Int = 60, sexType: String? = null): SwHomeBundle
    suspend fun swFuncNextHome(distance: Int = 100, minAge: Int = 18, maxAge: Int = 60, sexType: String? = null): List<SwPersonCard>
    suspend fun swFuncLoadDetail(userId: String): SwPersonDetail?
    suspend fun swFuncIsMatched(userId: String): Boolean
    suspend fun swFuncPass(userId: String, busiSource: String): SwActionResult
    suspend fun swFuncLike(card: SwPersonCard, busiSource: String): SwActionResult
    suspend fun swFuncLoadLikes(likedByMe: Boolean): List<SwPersonCard>
    suspend fun swFuncUnlockLike(card: SwPersonCard): SwActionResult
    suspend fun swFuncFlash(card: SwPersonCard, source: String, firstMsg: String): SwActionResult
    suspend fun swFuncLoadThreads(): List<SwThreadItem>
    suspend fun swFuncLoadChat(relationId: String): Pair<SwPersonDetail?, List<SwChatItem>>
    suspend fun swFuncSendChat(relationId: String, userId: String, nickname: String, avatar: String, body: String): SwActionResult
    suspend fun swFuncSendMedia(relationId: String, userId: String, nickname: String, avatar: String, path: String, video: Boolean): SwActionResult
    suspend fun swFuncReportLocation(lat: String, lng: String, country: String, state: String, city: String, granted: Int)
    suspend fun swFuncReportNotify(enabled: Boolean)
    fun swFuncIncoming(): Flow<SwIncomingChat>
    suspend fun swFuncLoadProfile(): SwProfileSnapshot
    suspend fun swFuncUpdateNickname(nickname: String): SwActionResult
    suspend fun swFuncUpdateAvatar(path: String): SwActionResult
    suspend fun swFuncUpdateAbout(sign: String, tags: List<String>): SwActionResult
    suspend fun swFuncFeedback(details: String, email: String = ""): SwActionResult
    suspend fun swFuncLoadOffers(rechargeType: String): List<SwProductOffer>
    suspend fun swFuncLoadCatalog(rechargeType: String): SwPayCatalog
    suspend fun swFuncVisitors(): List<SwVisitorRow>
    suspend fun swFuncReportReasons(): List<SwReportReason>
    suspend fun swFuncReport(userId: String, types: List<String>, detail: String): SwActionResult
    suspend fun swFuncBlock(userId: String, relationId: String = "", nickname: String = "", avatar: String = ""): SwActionResult
    fun swFuncBlocked(): List<SwBlockedPerson>
    suspend fun swFuncSignOut()
    suspend fun swFuncDeleteNotice(): String
    suspend fun swFuncDeleteAccount(): SwActionResult
    suspend fun swFuncAppUpdate(): SwAppUpdate?
    suspend fun swFuncWebPay(offer: SwProductOffer, rechargeType: String, entry: String, scenario: String, channelId: String, payType: String): String?
    suspend fun swFuncTestPurchase(offer: SwProductOffer, rechargeType: String, entry: String, scenario: String): SwActionResult
    fun swFuncFavoriteIds(): List<String>
    fun swFuncToggleFavorite(userId: String)
    fun swFuncAgreementAccepted(): Boolean
    fun swFuncAcceptAgreement()
    fun swFuncMarkFlashUsed()
    fun swFuncFlashUsedLocally(): Boolean
}
