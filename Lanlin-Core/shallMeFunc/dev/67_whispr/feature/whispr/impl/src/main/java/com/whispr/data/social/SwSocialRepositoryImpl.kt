package com.whispr.data.social

import com.whispr.data.db.SwLocalStore
import com.whispr.data.db.SwSessionStore
import com.whispr.data.im.SwImClient
import com.whispr.data.media.SwOssUploader
import com.whispr.domain.social.SwActionResult
import com.whispr.domain.social.SwBlockedPerson
import com.whispr.domain.social.SwAppUpdate
import com.whispr.domain.social.SwChatItem
import com.whispr.domain.social.SwHomeBundle
import com.whispr.domain.social.SwPayCatalog
import com.whispr.domain.social.SwPayChannel
import com.whispr.domain.social.SwPersonCard
import com.whispr.domain.social.SwPersonDetail
import com.whispr.domain.social.SwPrivilege
import com.whispr.domain.social.SwProductOffer
import com.whispr.domain.social.SwProfileSnapshot
import com.whispr.domain.social.SwReportReason
import com.whispr.domain.social.SwVisitorRow
import com.whispr.domain.social.SwSocialRepository
import com.whispr.domain.social.SwThreadItem
import com.whispr.domain.social.SwTurnOn
import com.whispr.net.SwNetCode
import com.whispr.net.SwNetState
import com.whispr.net.SwShallWeRepository
import com.whispr.net.ext.SwMsgType
import com.whispr.net.ext.SwVersionType
import com.whispr.net.ext.isTrue
import com.whispr.net.ext.swFuncToImageUrl
import com.whispr.net.ext.SwGenderType
import com.whispr.net.model.SwLookingForBean
import com.whispr.net.model.SwSocialCardBean
import com.whispr.net.model.SwUserInfoBean
import com.whispr.net.model.SwWlmBean


class SwSocialRepositoryImpl(
    private val swVarRemote: SwShallWeRepository,
    private val swVarLocal: SwLocalStore,
    private val swVarSession: SwSessionStore,
    private val swVarIm: SwImClient,
    private val swVarOss: SwOssUploader,
) : SwSocialRepository {
    override suspend fun swFuncLoadHome(distance: Int, minAge: Int, maxAge: Int, sexType: String?): SwHomeBundle {
        val cards = swVarRemote.swFuncCards(distance = distance, minAge = minAge, maxAge = maxAge, sexType = sexType)
        val people = when (cards) {
            is SwNetState.SwSuccess -> cards.swVarData?.swVarUserList.orEmpty().map { it.swFuncToCard() }
            is SwNetState.SwFailure -> throw cards.swVarError
        }
        return SwHomeBundle(
            swVarPeople = people,
            swVarProfile = swFuncLoadProfile(),
            swVarFavorites = swFuncFavoriteIds(),
        )
    }

    override suspend fun swFuncNextHome(distance: Int, minAge: Int, maxAge: Int, sexType: String?): List<SwPersonCard> {
        val cards = swVarRemote.swFuncCards(distance = distance, minAge = minAge, maxAge = maxAge, sexType = sexType)
        return when (cards) {
            is SwNetState.SwSuccess -> cards.swVarData?.swVarUserList.orEmpty().map { it.swFuncToCard() }
            is SwNetState.SwFailure -> throw cards.swVarError
        }
    }

    override suspend fun swFuncLoadDetail(userId: String): SwPersonDetail? {
        return when (val state = swVarRemote.swFuncUserHomePage(userId)) {
            is SwNetState.SwSuccess -> state.swVarData?.let { user -> user.swFuncToDetail().swFuncWithCatalog(user) }
            is SwNetState.SwFailure -> throw state.swVarError
        }
    }

    override suspend fun swFuncIsMatched(userId: String): Boolean {
        if (userId.isBlank()) return false
        return when (val state = swVarRemote.swFuncRelationListInfo("Love")) {
            is SwNetState.SwSuccess -> state.swVarData?.values.orEmpty().any { row ->
                row.swVarUserId == userId && !row.swVarRelationId.isNullOrBlank()
            }
            is SwNetState.SwFailure -> false
        }
    }

    override suspend fun swFuncPass(userId: String, busiSource: String): SwActionResult {
        return swVarRemote.swFuncLeft(userId, busiSource, "Click").swFuncToAction()
    }

    override suspend fun swFuncLike(card: SwPersonCard, busiSource: String): SwActionResult {
        return when (val state = swVarRemote.swFuncRight(card.swVarUserId, busiSource, "Click")) {
            is SwNetState.SwSuccess -> {
                val relationId = state.swVarData?.swVarGroupId.orEmpty()
                if (relationId.isNotEmpty()) {
                    swVarLocal.swFuncSaveThread(card.swVarUserId, relationId, card.swVarNickname, card.swVarCover, "You liked ${card.swVarNickname}")
                    SwActionResult.SwMatched(relationId)
                } else {
                    SwActionResult.SwOk
                }
            }
            is SwNetState.SwFailure -> state.swFuncToAction()
        }
    }

    override suspend fun swFuncLoadLikes(likedByMe: Boolean): List<SwPersonCard> {
        val state = if (likedByMe) swVarRemote.swFuncWlmLiked(0, 20) else swVarRemote.swFuncWlmPage(0, 20)
        return when (state) {
            is SwNetState.SwSuccess -> state.swVarData?.swVarUserList.orEmpty().map { it.swFuncToCard() }
            is SwNetState.SwFailure -> throw state.swVarError
        }
    }

    override suspend fun swFuncUnlockLike(card: SwPersonCard): SwActionResult {
        return when (val state = swVarRemote.swFuncUnlockWlm(card.swVarUserId, "Wlm", "Click")) {
            is SwNetState.SwSuccess -> {
                val relationId = state.swVarData?.swVarGroupId.orEmpty()
                if (relationId.isNotEmpty()) {
                    swVarLocal.swFuncSaveThread(card.swVarUserId, relationId, card.swVarNickname, card.swVarCover, "It's a match")
                }
                SwActionResult.SwMatched(relationId)
            }
            is SwNetState.SwFailure -> state.swFuncToAction()
        }
    }

    override suspend fun swFuncFlash(card: SwPersonCard, source: String, firstMsg: String): SwActionResult {
        return when (val state = swVarRemote.swFuncFlashChat(card.swVarUserId, source, "Click", firstMsg)) {
            is SwNetState.SwSuccess -> {
                swFuncMarkFlashUsed()
                val relationId = state.swVarData?.swVarGroupId.orEmpty()
                if (relationId.isNotEmpty()) {
                    swVarLocal.swFuncSaveThread(card.swVarUserId, relationId, card.swVarNickname, card.swVarCover, firstMsg)
                    swVarLocal.swFuncSaveMessage(relationId, true, firstMsg)
                }
                SwActionResult.SwMatched(relationId)
            }
            is SwNetState.SwFailure -> state.swFuncToAction()
        }
    }

    override suspend fun swFuncLoadThreads(): List<SwThreadItem> {
        val relationState = swVarRemote.swFuncRelationListInfo("Love")
        val remote = when (relationState) {
            is SwNetState.SwSuccess -> relationState.swVarData?.values.orEmpty()
            is SwNetState.SwFailure -> {
                if (!swVarIm.swFuncConnect()) throw relationState.swVarError
                emptyList()
            }
        }
        val onlineIds = remote.filter { it.swVarOnlineStatus == "Online" }.map { it.swVarUserId.orEmpty() }.toSet()
        val local = swVarLocal.swFuncThreads()
        val mineId = swVarSession.swFuncCurrent()?.swVarUserId?.toString().orEmpty()
        val merged = linkedMapOf<String, SwThreadItem>()
        swVarIm.swFuncThreads().forEach { thread ->
            val saved = local.firstOrNull { it.swVarRelationId == thread.swVarRelationId }
            val showsSelf = mineId.isNotBlank() && thread.swVarUserId == mineId
            val nickname = when {
                showsSelf -> saved?.swVarNickname?.takeIf { it.isNotBlank() } ?: "Member"
                else -> thread.swVarNickname.takeUnless { it == "Member" || it.isBlank() } ?: saved?.swVarNickname ?: thread.swVarNickname
            }
            val avatar = when {
                showsSelf -> saved?.swVarAvatar.orEmpty().swFuncToImageUrl()
                else -> thread.swVarAvatar.swFuncToImageUrl().ifBlank { saved?.swVarAvatar.orEmpty().swFuncToImageUrl() }
            }
            val userId = when {
                showsSelf -> saved?.swVarUserId?.takeIf { it.isNotBlank() } ?: thread.swVarUserId
                else -> thread.swVarUserId.takeUnless { it == thread.swVarRelationId } ?: saved?.swVarUserId ?: thread.swVarUserId
            }
            merged[thread.swVarRelationId] = thread.copy(
                swVarUserId = userId,
                swVarNickname = nickname,
                swVarAvatar = avatar,
                swVarLastMessage = thread.swVarLastMessage.ifBlank { saved?.swVarLastMessage.orEmpty() },
                swVarOnline = userId in onlineIds,
            )
        }
        local.forEach { row ->
            if (merged.containsKey(row.swVarRelationId)) return@forEach
            merged[row.swVarRelationId] = SwThreadItem(
                swVarUserId = row.swVarUserId,
                swVarRelationId = row.swVarRelationId,
                swVarNickname = row.swVarNickname,
                swVarAvatar = row.swVarAvatar,
                swVarLastMessage = row.swVarLastMessage,
                swVarOnline = row.swVarUserId in onlineIds,
            )
        }
        val blocked = swVarLocal.swFuncBlocked()
        val blockedUsers = blocked.map { it.swVarUserId }.filter { it.isNotBlank() }.toSet()
        val blockedRelations = blocked.map { it.swVarRelationId }.filter { it.isNotBlank() }.toSet()
        return merged.values.filter { item ->
            item.swVarUserId !in blockedUsers && item.swVarRelationId !in blockedRelations
        }.toList()
    }

    override suspend fun swFuncLoadChat(relationId: String): Pair<SwPersonDetail?, List<SwChatItem>> {
        val headerState = swVarRemote.swFuncChatBasic(relationId)
        if (headerState is SwNetState.SwFailure) {
            val history = swVarIm.swFuncHistory(relationId)
            if (history.isEmpty()) throw headerState.swVarError
            return null to history
        }
        val header = (headerState as SwNetState.SwSuccess).swVarData?.swVarFriendUser?.swFuncToDetail()
        if (header != null) {
            swVarLocal.swFuncSaveThread(
                header.swVarCard.swVarUserId,
                relationId,
                header.swVarCard.swVarNickname,
                header.swVarCard.swVarAvatar.ifBlank { header.swVarCard.swVarCover },
                swVarLocal.swFuncThreads().firstOrNull { it.swVarRelationId == relationId }?.swVarLastMessage.orEmpty(),
            )
        }
        val remoteLines = swVarIm.swFuncHistory(relationId)
        val lines = remoteLines.ifEmpty {
            swVarLocal.swFuncMessages(relationId).map { line ->
                SwChatItem(swVarId = line.swVarId, swVarMine = line.swVarMine, swVarBody = line.swVarBody)
            }
        }
        return header to lines
    }

    override suspend fun swFuncSendChat(
        relationId: String,
        userId: String,
        nickname: String,
        avatar: String,
        body: String,
    ): SwActionResult {
        val party = swFuncChatParty(relationId, userId, nickname, avatar)
        return when (val state = swVarRemote.swFuncSendMessage(relationId, SwMsgType.TEXT, body)) {
            is SwNetState.SwSuccess -> {
                val delivered = swVarIm.swFuncSendText(
                    relationId = relationId,
                    userId = party.swVarUserId,
                    nickname = party.swVarNickname,
                    avatar = party.swVarAvatar,
                    source = party.swVarSource,
                    body = body,
                    msgId = state.swVarData?.swVarMsgId,
                )
                if (!delivered) return SwActionResult.SwFailed("Message was not delivered")
                swVarLocal.swFuncSaveThread(party.swVarUserId, relationId, party.swVarNickname, party.swVarAvatar.swFuncToImageUrl(), body)
                SwActionResult.SwOk
            }
            is SwNetState.SwFailure -> state.swFuncToAction()
        }
    }

    override suspend fun swFuncSendMedia(
        relationId: String,
        userId: String,
        nickname: String,
        avatar: String,
        path: String,
        video: Boolean,
    ): SwActionResult {
        val userKey = swVarSession.swFuncCurrent()?.swVarUserId?.toString().orEmpty()
        var cover = ""
        var duration = 0L
        if (video) {
            val meta = swVarOss.swFuncVideoCover(path)
            duration = meta.first
            val frame = meta.second
            if (frame != null) {
                val stamp = userKey.ifBlank { "cover" }
                cover = swVarOss.swFuncUploadBytes(frame, "vio/$stamp${System.currentTimeMillis()}.jpg").orEmpty()
            }
        }
        val key = swVarOss.swFuncUpload(path, video, userKey) ?: return SwActionResult.SwFailed("Upload failed")
        val type = if (video) SwMsgType.V else SwMsgType.P
        val party = swFuncChatParty(relationId, userId, nickname, avatar)
        return when (val state = swVarRemote.swFuncSendMessage(relationId, type, key, cover)) {
            is SwNetState.SwSuccess -> {
                val delivered = swVarIm.swFuncSendMedia(
                    relationId = relationId,
                    userId = party.swVarUserId,
                    nickname = party.swVarNickname,
                    avatar = party.swVarAvatar,
                    source = party.swVarSource,
                    video = video,
                    objectKey = key,
                    cover = cover,
                    duration = duration,
                    msgId = state.swVarData?.swVarMsgId,
                )
                if (!delivered) return SwActionResult.SwFailed("Message was not delivered")
                val preview = if (video) "Video" else "Photo"
                swVarLocal.swFuncSaveThread(party.swVarUserId, relationId, party.swVarNickname, party.swVarAvatar.swFuncToImageUrl(), preview)
                SwActionResult.SwOk
            }
            is SwNetState.SwFailure -> state.swFuncToAction()
        }
    }

    override suspend fun swFuncUpdateAvatar(path: String): SwActionResult {
        val userId = swVarSession.swFuncCurrent()?.swVarUserId?.toString().orEmpty()
        val key = swVarOss.swFuncUploadAvatar(path, userId) ?: return SwActionResult.SwFailed("Upload failed")
        val result = swVarRemote.swFuncUpdateUserInfo(swVarHeadPic = key).swFuncToAction()
        if (result is SwActionResult.SwOk) swVarSession.swFuncSaveHeadPic(key)
        return result
    }

    private suspend fun swFuncChatParty(relationId: String, userId: String, nickname: String, avatar: String): SwChatParty {
        val basic = (swVarRemote.swFuncChatBasic(relationId) as? SwNetState.SwSuccess)?.swVarData
        basic?.swVarUser?.swVarHeadPic?.let { swVarSession.swFuncSaveHeadPic(it) }
        val friend = basic?.swVarFriendUser
        return SwChatParty(
            swVarUserId = friend?.swVarUserId?.toString().orEmpty().ifBlank { userId },
            swVarNickname = friend?.swVarNickname.orEmpty().ifBlank { nickname },
            swVarAvatar = friend?.swVarHeadPic.orEmpty().ifBlank { avatar },
            swVarSource = basic?.swVarMatchSource.orEmpty(),
        )
    }

    override suspend fun swFuncReportLocation(lat: String, lng: String, country: String, state: String, city: String, granted: Int) {
        runCatching { swVarRemote.swFuncUpdateLocation(lat, lng, country, state, city, granted) }
    }

    override suspend fun swFuncReportNotify(enabled: Boolean) {
        runCatching { swVarRemote.swFuncUpdateSetting("APP_NOTIFY_GRANT", if (enabled) "1" else "0") }
    }

    override fun swFuncIncoming() = swVarIm.swFuncIncoming()

    override suspend fun swFuncLoadProfile(): SwProfileSnapshot {
        return when (val state = swVarRemote.swFuncMyInfo()) {
            is SwNetState.SwSuccess -> {
                val profile = state.swVarData?.swFuncToProfile() ?: swFuncEmptyProfile()
                swVarSession.swFuncSaveHeadPic(state.swVarData?.swVarHeadPic.orEmpty().ifBlank { profile.swVarAvatar })
                profile
            }
            is SwNetState.SwFailure -> throw state.swVarError
        }
    }

    override suspend fun swFuncUpdateNickname(nickname: String): SwActionResult {
        return swVarRemote.swFuncUpdateUserInfo(swVarNickname = nickname).swFuncToAction()
    }

    override suspend fun swFuncUpdateAbout(sign: String, tags: List<String>): SwActionResult {
        return swVarRemote.swFuncUpdateUserInfo(mySign = sign, swVarHobbyTags = tags).swFuncToAction()
    }

    override suspend fun swFuncFeedback(details: String, email: String): SwActionResult {
        val contact = email.ifBlank { swVarSession.swFuncCurrent()?.swVarNickname.orEmpty() }
        return swVarRemote.swFuncFeedback(details, contact).swFuncToAction()
    }

    override suspend fun swFuncLoadCatalog(rechargeType: String): SwPayCatalog {
        return when (val state = swVarRemote.swFuncRechargeInfo(rechargeType)) {
            is SwNetState.SwSuccess -> {
                val data = state.swVarData
                val offers = data?.swVarTplList.orEmpty().map { tpl ->
                    SwProductOffer(
                        swVarProductId = tpl.swVarProductId,
                        swVarTplId = tpl.swVarTplId,
                        swVarTitle = tpl.swVarTplName.orEmpty().ifBlank { tpl.swVarCount.orEmpty() },
                        swVarPrice = tpl.swVarGoogleMoney ?: tpl.swVarMoney.orEmpty(),
                        swVarCount = tpl.swVarCount.orEmpty(),
                        swVarDayPrice = tpl.swVarDayMoney.orEmpty(),
                        swVarDefault = tpl.swVarDefaultTpl.isTrue(),
                    )
                }
                val privileges = data?.swVarPrivilegeList.orEmpty().mapNotNull { item ->
                    val title = item.swVarTitle.orEmpty()
                    val remark = item.swVarRemark.orEmpty()
                    if (title.isBlank() && remark.isBlank()) {
                        null
                    } else {
                        SwPrivilege(swVarTitle = title.ifBlank { remark }, swVarRemark = if (title.isBlank()) "" else remark)
                    }
                }
                val channels = data?.swVarThreePayChannelList.orEmpty().map { channel ->
                    SwPayChannel(
                        swVarId = channel.swVarChannelId.orEmpty(),
                        swVarName = channel.swVarChannelName.orEmpty().ifBlank { channel.swVarChannelCode.orEmpty() },
                        swVarCode = channel.swVarChannelCode.orEmpty(),
                        swVarGoogle = channel.swVarChannelCode == "GooglePay",
                    )
                }
                SwPayCatalog(swVarOffers = offers, swVarPrivileges = privileges, swVarChannels = channels)
            }
            is SwNetState.SwFailure -> throw state.swVarError
        }
    }

    override suspend fun swFuncVisitors(): List<SwVisitorRow> {
        return when (val state = swVarRemote.swFuncMyVisitor()) {
            is SwNetState.SwSuccess -> state.swVarData?.swVarUserList.orEmpty().map { user ->
                SwVisitorRow(
                    swVarUserId = user.swVarUserId.orEmpty(),
                    swVarNickname = user.swVarNickname.orEmpty().ifBlank { "Visitor" },
                    swVarAvatar = user.swVarHeadPic.swFuncToImageUrl(),
                    swVarAge = user.swVarAge.orEmpty(),
                    swVarTimes = user.swVarVisitorTimes ?: 0,
                )
            }
            is SwNetState.SwFailure -> throw state.swVarError
        }
    }

    override suspend fun swFuncReportReasons(): List<SwReportReason> {
        return when (val state = swVarRemote.swFuncInitReportType()) {
            is SwNetState.SwSuccess -> state.swVarData.orEmpty().map { reason ->
                SwReportReason(swVarType = reason.swVarReportType, swVarName = reason.swVarReportTypeName)
            }
            is SwNetState.SwFailure -> emptyList()
        }
    }

    override suspend fun swFuncReport(userId: String, types: List<String>, detail: String): SwActionResult {
        return swVarRemote.swFuncReport(userId, types, detail).swFuncToAction()
    }

    override suspend fun swFuncBlock(userId: String, relationId: String, nickname: String, avatar: String): SwActionResult {
        val state = swVarRemote.swFuncAddBlack(userId)
        val result = if (state is SwNetState.SwFailure && state.swVarError.swVarCode == SwNetCode.ERROR_TIPS) {
            SwActionResult.SwOk
        } else {
            state.swFuncToAction()
        }
        if (result !is SwActionResult.SwFailed) {
            swVarLocal.swFuncRememberBlocked(userId, nickname, avatar, relationId)
            swVarLocal.swFuncDeleteThread(relationId, userId)
            swVarIm.swFuncRemoveConversation(relationId)
        }
        return result
    }

    override fun swFuncBlocked(): List<SwBlockedPerson> = swVarLocal.swFuncBlocked()

    override suspend fun swFuncSignOut() {
        swVarRemote.swFuncSignOut()
        swVarSession.swFuncClear()
    }

    override suspend fun swFuncDeleteNotice(): String {
        return when (val state = swVarRemote.swFuncDestroyCheck()) {
            is SwNetState.SwSuccess -> state.swVarData?.msg.orEmpty().ifBlank { "Delete this account? This cannot be undone." }
            is SwNetState.SwFailure -> state.swVarError.message ?: "Delete this account? This cannot be undone."
        }
    }

    override suspend fun swFuncDeleteAccount(): SwActionResult {
        val result = swVarRemote.swFuncDestroyAccount().swFuncToAction()
        if (result is SwActionResult.SwOk) swVarSession.swFuncClear()
        return result
    }

    override suspend fun swFuncAppUpdate(): SwAppUpdate? {
        return when (val state = swVarRemote.swFuncNewVersion()) {
            is SwNetState.SwSuccess -> {
                val info = state.swVarData?.swVarVersion ?: return null
                if (!info.swFuncHasNewVersion()) return null
                SwAppUpdate(
                    swVarForce = info.swVarUpdateType == SwVersionType.FORCE,
                    swVarVersion = info.swVarNewVersion.orEmpty(),
                    swVarNotes = info.swVarUpdateContent.orEmpty(),
                    swVarUrl = info.swVarInstallUrl.orEmpty(),
                )
            }
            is SwNetState.SwFailure -> null
        }
    }

    override suspend fun swFuncWebPay(
        offer: SwProductOffer,
        rechargeType: String,
        entry: String,
        scenario: String,
        channelId: String,
        payType: String,
    ): String? {
        val order = swVarRemote.swFuncCreateOrder(
            payType = payType.ifBlank { "GooglePay" },
            swVarProductId = offer.swVarProductId,
            swVarTplId = offer.swVarTplId,
            rechargeEntry = entry,
            channelId = channelId,
            adid = null,
            rechargeScenario = scenario,
        )
        return when (order) {
            is SwNetState.SwSuccess -> order.swVarData?.swVarContent?.swVarPayUrl?.takeIf { it.isNotBlank() }
                ?: order.swVarData?.swVarContentString?.takeIf { it.startsWith("http") }
            is SwNetState.SwFailure -> null
        }
    }

    override suspend fun swFuncLoadOffers(rechargeType: String): List<SwProductOffer> {
        return when (val state = swVarRemote.swFuncRechargeInfo(rechargeType)) {
            is SwNetState.SwSuccess -> state.swVarData?.swVarTplList.orEmpty().map { tpl ->
                SwProductOffer(
                    swVarProductId = tpl.swVarProductId,
                    swVarTplId = tpl.swVarTplId,
                    swVarTitle = tpl.swVarTplName.orEmpty().ifBlank { tpl.swVarCount.orEmpty() },
                    swVarPrice = tpl.swVarGoogleMoney ?: tpl.swVarMoney.orEmpty(),
                        swVarCount = tpl.swVarCount.orEmpty(),
                        swVarDayPrice = tpl.swVarDayMoney.orEmpty(),
                        swVarDefault = tpl.swVarDefaultTpl.isTrue(),
                )
            }
            is SwNetState.SwFailure -> emptyList()
        }
    }

    override suspend fun swFuncTestPurchase(
        offer: SwProductOffer,
        rechargeType: String,
        entry: String,
        scenario: String,
    ): SwActionResult {
        val order = swVarRemote.swFuncCreateOrder(
            payType = "GooglePay",
            swVarProductId = offer.swVarProductId,
            swVarTplId = offer.swVarTplId,
            rechargeEntry = entry,
            channelId = "",
            adid = null,
            rechargeScenario = scenario,
        )
        val bizId = when (order) {
            is SwNetState.SwSuccess -> order.swVarData?.swVarBizId
            is SwNetState.SwFailure -> return order.swFuncToAction()
        }
        return swVarRemote.swFuncTestPay(bizId).swFuncToAction()
    }

    override fun swFuncFavoriteIds(): List<String> = swVarLocal.swFuncFavoriteIds().toList()

    override fun swFuncToggleFavorite(userId: String) {
        swVarLocal.swFuncToggleFavorite(userId)
    }

    override fun swFuncAgreementAccepted(): Boolean = swVarLocal.swFuncPref(PREF_AGREEMENT) == "1"

    override fun swFuncAcceptAgreement() {
        swVarLocal.swFuncPutPref(PREF_AGREEMENT, "1")
    }

    override fun swFuncMarkFlashUsed() {
        swVarLocal.swFuncPutPref(PREF_FLASH, "1")
    }

    override fun swFuncFlashUsedLocally(): Boolean = swVarLocal.swFuncPref(PREF_FLASH) == "1"

    private fun swFuncEmptyProfile(): SwProfileSnapshot {
        val saved = swVarSession.swFuncCurrent()
        return SwProfileSnapshot(
            swVarNickname = saved?.swVarNickname.orEmpty(),
            swVarAvatar = "",
            swVarVip = false,
            swVarWlmCount = 0,
            swVarFlashCount = 0,
            swVarFreeFlash = 0,
            swVarUsedFlash = swFuncFlashUsedLocally(),
        )
    }

    private fun SwNetState<*>.swFuncToAction(): SwActionResult {
        return when (this) {
            is SwNetState.SwSuccess -> SwActionResult.SwOk
            is SwNetState.SwFailure -> when (swVarError.swVarCode) {
                SwNetCode.INSUFFICIENT_BALANCE,
                SwNetCode.WLM_LIMIT,
                SwNetCode.FLASHCHAT_LIMIT,
                -> SwActionResult.SwNeedPay(swVarError.swVarCode ?: 0)
                else -> SwActionResult.SwFailed(swVarError.message ?: "Request failed", swVarError.swVarCode ?: 0)
            }
        }
    }

    private fun SwSocialCardBean.swFuncToCard(): SwPersonCard {
        return SwPersonCard(
            swVarUserId = swVarUserId.orEmpty(),
            swVarNickname = swVarNickname.orEmpty().ifBlank { "Member" },
            swVarAvatar = swVarHeadPic.swFuncToImageUrl(),
            swVarCover = (swVarCoverPic ?: swVarHeadPic).swFuncToImageUrl(),
            swVarAge = swVarAge ?: 0,
            swVarAim = swVarAim.orEmpty(),
            swVarTags = swVarHobbyTags.orEmpty(),
            swVarOnline = swVarOnlineStatus == "Online",
            swVarDistance = swVarLocation.orEmpty(),
            swVarVip = isVip(),
            swVarSex = swVarSexType.orEmpty(),
            swVarCovers = swVarCoverPics.mapNotNull { it?.swFuncToImageUrl()?.takeIf { url -> url.isNotBlank() } },
            swVarTurnOns = swVarTurnOnsTags.orEmpty(),
        )
    }

    private fun SwWlmBean.swFuncToCard(): SwPersonCard {
        return SwPersonCard(
            swVarUserId = swVarUserId,
            swVarNickname = swVarNickname.orEmpty().ifBlank { "Member" },
            swVarAvatar = swVarHeadPic.swFuncToImageUrl(),
            swVarCover = (swVarCoverPic ?: swVarHeadPic).swFuncToImageUrl(),
            swVarAge = swVarAge,
            swVarAim = swVarAim.orEmpty(),
            swVarTags = swVarHobbyTags.orEmpty(),
            swVarOnline = swVarOnlineStatus == "Online",
            swVarDistance = swVarDistance.orEmpty(),
            swVarVip = isVip(),
            swVarSex = swVarSexType.orEmpty(),
            swVarCovers = swVarCoverPics.orEmpty().map { it.swFuncToImageUrl() },
            swVarTurnOns = swVarTurnOnsTags.orEmpty(),
        )
    }

    private fun SwUserInfoBean.swFuncToDetail(): SwPersonDetail {
        val card = SwPersonCard(
            swVarUserId = swVarUserId.toString(),
            swVarNickname = swVarNickname.orEmpty().ifBlank { "Member" },
            swVarAvatar = swVarHeadPic.swFuncToImageUrl(),
            swVarCover = (swVarCoverPic ?: swVarHeadPic).swFuncToImageUrl(),
            swVarAge = swVarAge?.toIntOrNull() ?: 0,
            swVarAim = swVarSocialAim.orEmpty(),
            swVarTags = swVarHobbyTagContents.orEmpty().filter { it.isNotBlank() }.ifEmpty { swVarHobbyTags.orEmpty() },
            swVarOnline = swVarOnlineStatus == "Online",
            swVarDistance = swVarCity.orEmpty(),
            swVarVip = isVip(),
            swVarSex = swVarSex.orEmpty(),
            swVarCovers = swVarCoverPics.map { it.swFuncToImageUrl() }.ifEmpty {
                listOfNotNull((swVarCoverPic ?: swVarHeadPic).swFuncToImageUrl().takeIf { it.isNotBlank() })
            },
            swVarTurnOns = swVarTurnOnsTags.orEmpty(),
        )
        return SwPersonDetail(
            swVarCard = card,
            swVarSign = swVarMySign.orEmpty(),
            swVarCity = swVarCity.orEmpty(),
            swVarProfession = swVarProfession.orEmpty(),
            swVarHeight = swVarHeight.orEmpty(),
            swVarWeight = swVarWeight.orEmpty(),
        )
    }

    private suspend fun SwPersonDetail.swFuncWithCatalog(user: SwUserInfoBean): SwPersonDetail {
        val aims = runCatching {
            swVarRemote.swFuncInitLookingFor().body()?.takeIf { it.swFuncIsSuccess() }?.swVarData.orEmpty()
        }.getOrDefault(emptyList())
        val catalog = runCatching {
            swVarRemote.swFuncInitTag2("TurnOns").body()?.takeIf { it.swFuncIsSuccess() }?.swVarData.orEmpty()
        }.getOrDefault(emptyList())
        val picked = user.swVarTurnOnsTags.orEmpty().toSet()
        val matched = catalog.filter { it.swVarUserTag in picked }
        val turnOns = if (matched.isNotEmpty()) {
            matched.map { label ->
                SwTurnOn(
                    swVarName = label.swVarTagName.orEmpty().ifBlank { label.swVarUserTag.orEmpty() },
                    swVarDesc = label.swVarTagDesc.orEmpty(),
                    swVarIcon = label.swVarTagUrl.swFuncToImageUrl(),
                )
            }
        } else {
            picked.map { tag -> SwTurnOn(swVarName = tag, swVarDesc = "", swVarIcon = "") }
        }
        return copy(
            swVarAimLines = swFuncAimLines(user.swVarSex.orEmpty(), user.swVarSocialAim.orEmpty(), aims),
            swVarTurnOnItems = turnOns,
        )
    }

    private fun swFuncAimLines(sex: String, aimName: String, aims: List<SwLookingForBean>): List<String> {
        if (aimName.isBlank()) return emptyList()
        val code = aims.find { it.swVarSocialAimName == aimName }?.swVarSocialAim
        val line = when (code) {
            "LongTermRelationship" -> "I want a long-term relationship"
            "EaseLoneliness" -> "I'm looking to ease loneliness"
            "FlirtOnline" -> "I'm here to flirt online"
            "FindSomeoneToChatWith" -> "I want to find someone to chat with"
            else -> aimName
        }
        val seeking = when (sex) {
            SwGenderType.MALE -> SwGenderType.FEMALE
            SwGenderType.FEMALE -> SwGenderType.MALE
            else -> ""
        }
        return listOfNotNull(
            sex.takeIf { it.isNotBlank() }?.let { "I'm $it" },
            seeking.takeIf { it.isNotBlank() }?.let { "I'm seeking for $it" },
            line,
        )
    }

    private fun SwUserInfoBean.swFuncToProfile(): SwProfileSnapshot {
        return SwProfileSnapshot(
            swVarNickname = swVarNickname.orEmpty(),
            swVarAvatar = swVarHeadPic.swFuncToImageUrl(),
            swVarVip = isVip(),
            swVarWlmCount = swVarWlmCount ?: 0,
            swVarFlashCount = swVarFlashChatCount ?: 0,
            swVarFreeFlash = swVarFreeFlashChatCount ?: 0,
            swVarUsedFlash = swFuncIsUsedFLC() || swFuncFlashUsedLocally(),
            swVarUserId = swVarUserId.toString(),
            swVarEmail = swVarEmail.orEmpty(),
            swVarAge = swVarAge.orEmpty(),
            swVarSex = swVarSex.orEmpty(),
            swVarVipExpire = swVarVipExpireDate.orEmpty(),
            swVarVisitorCount = swVarVisitorCnt ?: 0,
            swVarPhotoCount = swVarPrivatePhotoCount ?: 0,
            swVarVideoCount = swVarPrivateVideoCount ?: 0,
            swVarPremiumSeconds = swVarTimeLimitPremiumTtl ?: 0L,
            swVarSign = swVarMySign.orEmpty(),
            swVarTags = swVarHobbyTags.orEmpty(),
            swVarTurnOns = swVarTurnOnsTags.orEmpty(),
            swVarCovers = swVarCoverPics.map { it.swFuncToImageUrl() },
            swVarHeight = swVarHeight.orEmpty(),
            swVarWeight = swVarWeight.orEmpty(),
            swVarCity = swVarCity.orEmpty(),
            swVarAim = swVarSocialAim.orEmpty(),
        )
    }

    private companion object {
        const val PREF_AGREEMENT = "agreement"
        const val PREF_FLASH = "flash_used"
    }
}

private data class SwChatParty(
    val swVarUserId: String,
    val swVarNickname: String,
    val swVarAvatar: String,
    val swVarSource: String,
)
