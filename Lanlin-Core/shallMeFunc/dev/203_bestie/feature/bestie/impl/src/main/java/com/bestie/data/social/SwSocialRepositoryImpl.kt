package com.bestie.data.social

import com.bestie.data.db.SwLocalStore
import com.bestie.data.db.SwSessionStore
import com.bestie.data.im.SwImClient
import com.bestie.data.media.SwOssUploader
import com.bestie.domain.social.SwActionResult
import com.bestie.domain.social.SwAppUpdate
import com.bestie.domain.social.SwChatItem
import com.bestie.domain.social.SwHomeBundle
import com.bestie.domain.social.SwPayCatalog
import com.bestie.domain.social.SwPayChannel
import com.bestie.domain.social.SwPersonCard
import com.bestie.domain.social.SwPersonDetail
import com.bestie.domain.social.SwPrivilege
import com.bestie.domain.social.SwProductOffer
import com.bestie.domain.social.SwProfileSnapshot
import com.bestie.domain.social.SwReportReason
import com.bestie.domain.social.SwVisitorRow
import com.bestie.domain.social.SwSocialRepository
import com.bestie.domain.social.SwThreadItem
import com.bestie.domain.social.SwTurnOn
import com.bestie.net.SwNetCode
import com.bestie.net.SwNetState
import com.bestie.net.SwShallWeRepository
import com.bestie.net.ext.SwMsgType
import com.bestie.net.ext.SwVersionType
import com.bestie.net.ext.isTrue
import com.bestie.net.ext.toImageUrl
import com.bestie.net.ext.SwGenderType
import com.bestie.net.model.SwLookingForBean
import com.bestie.net.model.SwSocialCardBean
import com.bestie.net.model.SwUserInfoBean
import com.bestie.net.model.SwWlmBean


class SwSocialRepositoryImpl(
    private val remote: SwShallWeRepository,
    private val local: SwLocalStore,
    private val session: SwSessionStore,
    private val im: SwImClient,
    private val oss: SwOssUploader,
) : SwSocialRepository {
    override suspend fun swFuncLoadHome(distance: Int, minAge: Int, maxAge: Int, sexType: String?): SwHomeBundle {
        val cards = remote.swFuncCards(distance = distance, minAge = minAge, maxAge = maxAge, sexType = sexType)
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

    override suspend fun swFuncLoadDetail(userId: String): SwPersonDetail? {
        return when (val state = remote.swFuncUserHomePage(userId)) {
            is SwNetState.SwSuccess -> state.swVarData?.let { user -> user.swFuncToDetail().swFuncWithCatalog(user) }
            is SwNetState.SwFailure -> null
        }
    }

    override suspend fun swFuncPass(userId: String): SwActionResult {
        return remote.swFuncLeft(userId, "Home", "Click").swFuncToAction()
    }

    override suspend fun swFuncLike(card: SwPersonCard): SwActionResult {
        return when (val state = remote.swFuncRight(card.swVarUserId, "Home", "Click")) {
            is SwNetState.SwSuccess -> {
                val relationId = state.swVarData?.swVarGroupId.orEmpty()
                if (relationId.isNotEmpty()) {
                    local.swFuncSaveThread(card.swVarUserId, relationId, card.swVarNickname, card.swVarCover, "You liked ${card.swVarNickname}")
                    SwActionResult.SwMatched(relationId)
                } else {
                    SwActionResult.SwOk
                }
            }
            is SwNetState.SwFailure -> state.swFuncToAction()
        }
    }

    override suspend fun swFuncLoadLikes(likedByMe: Boolean): List<SwPersonCard> {
        val state = if (likedByMe) remote.swFuncWlmLiked(0, 20) else remote.swFuncWlmPage(0, 20)
        return when (state) {
            is SwNetState.SwSuccess -> state.swVarData?.swVarUserList.orEmpty().map { it.swFuncToCard() }
            is SwNetState.SwFailure -> throw state.swVarError
        }
    }

    override suspend fun swFuncUnlockLike(card: SwPersonCard): SwActionResult {
        return when (val state = remote.swFuncUnlockWlm(card.swVarUserId, "Wlm", "Click")) {
            is SwNetState.SwSuccess -> {
                val relationId = state.swVarData?.swVarGroupId.orEmpty()
                if (relationId.isNotEmpty()) {
                    local.swFuncSaveThread(card.swVarUserId, relationId, card.swVarNickname, card.swVarCover, "It's a match")
                }
                SwActionResult.SwMatched(relationId)
            }
            is SwNetState.SwFailure -> state.swFuncToAction()
        }
    }

    override suspend fun swFuncFlash(card: SwPersonCard, source: String, firstMsg: String): SwActionResult {
        return when (val state = remote.swFuncFlashChat(card.swVarUserId, source, "Click", firstMsg)) {
            is SwNetState.SwSuccess -> {
                swFuncMarkFlashUsed()
                val relationId = state.swVarData?.swVarGroupId.orEmpty()
                if (relationId.isNotEmpty()) {
                    local.swFuncSaveThread(card.swVarUserId, relationId, card.swVarNickname, card.swVarCover, firstMsg)
                    local.swFuncSaveMessage(relationId, true, firstMsg)
                }
                SwActionResult.SwMatched(relationId)
            }
            is SwNetState.SwFailure -> state.swFuncToAction()
        }
    }

    override suspend fun swFuncLoadThreads(): List<SwThreadItem> {
        val remoteRows = when (val state = remote.swFuncRelationListInfo("Love")) {
            is SwNetState.SwSuccess -> state.swVarData?.values.orEmpty()
            is SwNetState.SwFailure -> emptyList()
        }
        val onlineIds = remoteRows.filter { it.swVarOnlineStatus == "Online" }.map { it.swVarUserId.orEmpty() }.toSet()
        val savedThreads = local.swFuncThreads()
        val merged = linkedMapOf<String, SwThreadItem>()
        im.swFuncThreads().forEach { thread ->
            val saved = savedThreads.firstOrNull { it.swVarRelationId == thread.swVarRelationId }
            val nickname = thread.swVarNickname.takeUnless { it == "Member" || it.isBlank() } ?: saved?.swVarNickname ?: thread.swVarNickname
            val avatar = thread.swVarAvatar.toImageUrl().ifBlank { saved?.swVarAvatar.orEmpty().toImageUrl() }
            val userId = thread.swVarUserId.takeUnless { it == thread.swVarRelationId } ?: saved?.swVarUserId ?: thread.swVarUserId
            merged[thread.swVarRelationId] = thread.copy(
                swVarUserId = userId,
                swVarNickname = nickname,
                swVarAvatar = avatar,
                swVarLastMessage = thread.swVarLastMessage.ifBlank { saved?.swVarLastMessage.orEmpty() },
                swVarOnline = userId in onlineIds,
            )
        }
        savedThreads.forEach { row ->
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
        return merged.values.toList()
    }

    override suspend fun swFuncLoadChat(relationId: String): Pair<SwPersonDetail?, List<SwChatItem>> {
        val header = when (val state = remote.swFuncChatBasic(relationId)) {
            is SwNetState.SwSuccess -> state.swVarData?.swVarFriendUser?.swFuncToDetail()
            is SwNetState.SwFailure -> null
        }
        if (header != null) {
            local.swFuncSaveThread(
                header.swVarCard.swVarUserId,
                relationId,
                header.swVarCard.swVarNickname,
                header.swVarCard.swVarAvatar.ifBlank { header.swVarCard.swVarCover },
                local.swFuncThreads().firstOrNull { it.swVarRelationId == relationId }?.swVarLastMessage.orEmpty(),
            )
        }
        val remoteLines = im.swFuncHistory(relationId)
        val lines = remoteLines.ifEmpty {
            local.swFuncMessages(relationId).map { line ->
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
        return when (val state = remote.swFuncSendMessage(relationId, SwMsgType.TEXT, body)) {
            is SwNetState.SwSuccess -> {
                val delivered = im.swFuncSendText(
                    relationId = relationId,
                    userId = party.swVarUserId,
                    nickname = party.swVarNickname,
                    avatar = party.swVarAvatar,
                    source = party.swVarSource,
                    body = body,
                    msgId = state.swVarData?.swVarMsgId,
                )
                if (!delivered) return SwActionResult.SwFailed("Message was not delivered")
                local.swFuncSaveThread(party.swVarUserId, relationId, party.swVarNickname, party.swVarAvatar.toImageUrl(), body)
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
        val userKey = session.swFuncCurrent()?.swVarUserId?.toString().orEmpty()
        var cover = ""
        var duration = 0L
        if (video) {
            val meta = oss.swFuncVideoCover(path)
            duration = meta.first
            val frame = meta.second
            if (frame != null) {
                val stamp = userKey.ifBlank { "cover" }
                cover = oss.swFuncUploadBytes(frame, "vio/$stamp${System.currentTimeMillis()}.jpg").orEmpty()
            }
        }
        val key = oss.swFuncUpload(path, video, userKey) ?: return SwActionResult.SwFailed("Upload failed")
        val type = if (video) SwMsgType.V else SwMsgType.P
        val party = swFuncChatParty(relationId, userId, nickname, avatar)
        return when (val state = remote.swFuncSendMessage(relationId, type, key, cover)) {
            is SwNetState.SwSuccess -> {
                val delivered = im.swFuncSendMedia(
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
                local.swFuncSaveThread(party.swVarUserId, relationId, party.swVarNickname, party.swVarAvatar.toImageUrl(), preview)
                SwActionResult.SwOk
            }
            is SwNetState.SwFailure -> state.swFuncToAction()
        }
    }

    override suspend fun swFuncUpdateAvatar(path: String): SwActionResult {
        val userId = session.swFuncCurrent()?.swVarUserId?.toString().orEmpty()
        val key = oss.swFuncUploadAvatar(path, userId) ?: return SwActionResult.SwFailed("Upload failed")
        val result = remote.swFuncUpdateUserInfo(headPic = key).swFuncToAction()
        if (result is SwActionResult.SwOk) session.swFuncSaveHeadPic(key)
        return result
    }

    private suspend fun swFuncChatParty(relationId: String, userId: String, nickname: String, avatar: String): SwChatParty {
        val basic = (remote.swFuncChatBasic(relationId) as? SwNetState.SwSuccess)?.swVarData
        basic?.swVarUser?.swVarHeadPic?.let { session.swFuncSaveHeadPic(it) }
        val friend = basic?.swVarFriendUser
        return SwChatParty(
            swVarUserId = friend?.swVarUserId?.toString().orEmpty().ifBlank { userId },
            swVarNickname = friend?.swVarNickname.orEmpty().ifBlank { nickname },
            swVarAvatar = friend?.swVarHeadPic.orEmpty().ifBlank { avatar },
            swVarSource = basic?.swVarMatchSource.orEmpty(),
        )
    }

    override suspend fun swFuncReportLocation(lat: String, lng: String, country: String, state: String, city: String, granted: Int) {
        runCatching { remote.swFuncUpdateLocation(lat, lng, country, state, city, granted) }
    }

    override suspend fun swFuncReportNotify(enabled: Boolean) {
        runCatching { remote.swFuncUpdateSetting("APP_NOTIFY_GRANT", if (enabled) "1" else "0") }
    }

    override fun swFuncIncoming() = im.swFuncIncoming()

    override suspend fun swFuncLoadProfile(): SwProfileSnapshot {
        return when (val state = remote.swFuncMyInfo()) {
            is SwNetState.SwSuccess -> {
                val profile = state.swVarData?.swFuncToProfile() ?: swFuncEmptyProfile()
                session.swFuncSaveHeadPic(state.swVarData?.swVarHeadPic.orEmpty().ifBlank { profile.swVarAvatar })
                profile
            }
            is SwNetState.SwFailure -> throw state.swVarError
        }
    }

    override suspend fun swFuncUpdateNickname(nickname: String): SwActionResult {
        return remote.swFuncUpdateUserInfo(nickname = nickname).swFuncToAction()
    }

    override suspend fun swFuncUpdateAbout(sign: String, tags: List<String>): SwActionResult {
        return remote.swFuncUpdateUserInfo(mySign = sign, hobbyTags = tags).swFuncToAction()
    }

    override suspend fun swFuncFeedback(details: String, email: String): SwActionResult {
        val contact = email.ifBlank { session.swFuncCurrent()?.swVarNickname.orEmpty() }
        return remote.swFuncFeedback(details, contact).swFuncToAction()
    }

    override suspend fun swFuncLoadCatalog(rechargeType: String): SwPayCatalog {
        return when (val state = remote.swFuncRechargeInfo(rechargeType)) {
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
        return when (val state = remote.swFuncMyVisitor()) {
            is SwNetState.SwSuccess -> state.swVarData?.swVarUserList.orEmpty().map { user ->
                SwVisitorRow(
                    swVarUserId = user.swVarUserId.orEmpty(),
                    swVarNickname = user.swVarNickname.orEmpty().ifBlank { "Visitor" },
                    swVarAvatar = user.swVarHeadPic.toImageUrl(),
                    swVarAge = user.swVarAge.orEmpty(),
                    swVarTimes = user.swVarVisitorTimes ?: 0,
                )
            }
            is SwNetState.SwFailure -> emptyList()
        }
    }

    override suspend fun swFuncReportReasons(): List<SwReportReason> {
        return when (val state = remote.swFuncInitReportType()) {
            is SwNetState.SwSuccess -> state.swVarData.orEmpty().map { reason ->
                SwReportReason(swVarType = reason.swVarReportType, swVarName = reason.swVarReportTypeName)
            }
            is SwNetState.SwFailure -> emptyList()
        }
    }

    override suspend fun swFuncReport(userId: String, types: List<String>, detail: String): SwActionResult {
        return remote.swFuncReport(userId, types, detail).swFuncToAction()
    }

    override suspend fun swFuncBlock(userId: String): SwActionResult {
        return remote.swFuncAddBlack(userId).swFuncToAction()
    }

    override suspend fun swFuncSignOut() {
        remote.swFuncSignOut()
        session.swFuncClear()
    }

    override suspend fun swFuncDeleteNotice(): String {
        return when (val state = remote.swFuncDestroyCheck()) {
            is SwNetState.SwSuccess -> state.swVarData?.swVarMsg.orEmpty().ifBlank { "Delete this account? This cannot be undone." }
            is SwNetState.SwFailure -> state.swVarError.message ?: "Delete this account? This cannot be undone."
        }
    }

    override suspend fun swFuncDeleteAccount(): SwActionResult {
        val result = remote.swFuncDestroyAccount().swFuncToAction()
        if (result is SwActionResult.SwOk) session.swFuncClear()
        return result
    }

    override suspend fun swFuncAppUpdate(): SwAppUpdate? {
        return when (val state = remote.swFuncNewVersion()) {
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
        val order = remote.swFuncCreateOrder(
            payType = payType.ifBlank { "GooglePay" },
            productId = offer.swVarProductId,
            tplId = offer.swVarTplId,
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
        return when (val state = remote.swFuncRechargeInfo(rechargeType)) {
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
        val order = remote.swFuncCreateOrder(
            payType = "GooglePay",
            productId = offer.swVarProductId,
            tplId = offer.swVarTplId,
            rechargeEntry = entry,
            channelId = "",
            adid = null,
            rechargeScenario = scenario,
        )
        val bizId = when (order) {
            is SwNetState.SwSuccess -> order.swVarData?.swVarBizId
            is SwNetState.SwFailure -> return order.swFuncToAction()
        }
        return remote.swFuncTestPay(bizId).swFuncToAction()
    }

    override fun swFuncFavoriteIds(): List<String> = local.swFuncFavoriteIds().toList()

    override fun swFuncToggleFavorite(userId: String) {
        local.swFuncToggleFavorite(userId)
    }

    override fun swFuncAgreementAccepted(): Boolean = local.swFuncPref(PREF_AGREEMENT) == "1"

    override fun swFuncAcceptAgreement() {
        local.swFuncPutPref(PREF_AGREEMENT, "1")
    }

    override fun swFuncMarkFlashUsed() {
        local.swFuncPutPref(PREF_FLASH, "1")
    }

    override fun swFuncFlashUsedLocally(): Boolean = local.swFuncPref(PREF_FLASH) == "1"

    private fun swFuncEmptyProfile(): SwProfileSnapshot {
        val saved = session.swFuncCurrent()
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
                else -> SwActionResult.SwFailed(swVarError.message ?: "Request failed")
            }
        }
    }

    private fun SwSocialCardBean.swFuncToCard(): SwPersonCard {
        return SwPersonCard(
            swVarUserId = swVarUserId.orEmpty(),
            swVarNickname = swVarNickname.orEmpty().ifBlank { "Member" },
            swVarAvatar = swVarHeadPic.toImageUrl(),
            swVarCover = (swVarCoverPic ?: swVarHeadPic).toImageUrl(),
            swVarAge = swVarAge ?: 0,
            swVarAim = swVarAim.orEmpty(),
            swVarTags = swVarHobbyTags.orEmpty(),
            swVarOnline = swVarOnlineStatus == "Online",
            swVarDistance = swVarLocation.orEmpty(),
            swVarVip = swFuncIsVip(),
            swVarSex = swVarSexType.orEmpty(),
            swVarCovers = swVarCoverPics.mapNotNull { it?.toImageUrl()?.takeIf { url -> url.isNotBlank() } },
            swVarTurnOns = swVarTurnOnsTags.orEmpty(),
        )
    }

    private fun SwWlmBean.swFuncToCard(): SwPersonCard {
        return SwPersonCard(
            swVarUserId = swVarUserId,
            swVarNickname = swVarNickname.orEmpty().ifBlank { "Member" },
            swVarAvatar = swVarHeadPic.toImageUrl(),
            swVarCover = (swVarCoverPic ?: swVarHeadPic).toImageUrl(),
            swVarAge = swVarAge,
            swVarAim = swVarAim.orEmpty(),
            swVarTags = swVarHobbyTags.orEmpty(),
            swVarOnline = swVarOnlineStatus == "Online",
            swVarDistance = swVarDistance.orEmpty(),
            swVarVip = swFuncIsVip(),
            swVarSex = swVarSexType.orEmpty(),
            swVarCovers = swVarCoverPics.orEmpty().map { it.toImageUrl() },
            swVarTurnOns = swVarTurnOnsTags.orEmpty(),
        )
    }

    private fun SwUserInfoBean.swFuncToDetail(): SwPersonDetail {
        val card = SwPersonCard(
            swVarUserId = swVarUserId.toString(),
            swVarNickname = swVarNickname.orEmpty().ifBlank { "Member" },
            swVarAvatar = swVarHeadPic.toImageUrl(),
            swVarCover = (swVarCoverPic ?: swVarHeadPic).toImageUrl(),
            swVarAge = swVarAge?.toIntOrNull() ?: 0,
            swVarAim = swVarSocialAim.orEmpty(),
            swVarTags = swVarHobbyTagContents.orEmpty().filter { it.isNotBlank() }.ifEmpty { swVarHobbyTags.orEmpty() },
            swVarOnline = swVarOnlineStatus == "Online",
            swVarDistance = swVarCity.orEmpty(),
            swVarVip = swFuncIsVip(),
            swVarSex = swVarSex.orEmpty(),
            swVarCovers = swVarCoverPics.map { it.toImageUrl() }.ifEmpty {
                listOfNotNull((swVarCoverPic ?: swVarHeadPic).toImageUrl().takeIf { it.isNotBlank() })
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
            remote.swFuncInitLookingFor().body()?.takeIf { it.swFuncIsSuccess() }?.swVarData.orEmpty()
        }.getOrDefault(emptyList())
        val catalog = runCatching {
            remote.swFuncInitTag2("TurnOns").body()?.takeIf { it.swFuncIsSuccess() }?.swVarData.orEmpty()
        }.getOrDefault(emptyList())
        val picked = user.swVarTurnOnsTags.orEmpty().toSet()
        val matched = catalog.filter { it.swVarUserTag in picked }
        val turnOns = if (matched.isNotEmpty()) {
            matched.map { label ->
                SwTurnOn(
                    swVarName = label.swVarTagName.orEmpty().ifBlank { label.swVarUserTag.orEmpty() },
                    swVarDesc = label.swVarTagDesc.orEmpty(),
                    swVarIcon = label.swVarTagUrl.toImageUrl(),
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
            swVarAvatar = swVarHeadPic.toImageUrl(),
            swVarVip = swFuncIsVip(),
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
            swVarCovers = swVarCoverPics.map { it.toImageUrl() },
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
