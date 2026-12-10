package com.whispr.domain.social

import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
data class SwPersonCard(
    val swVarUserId: String,
    val swVarNickname: String,
    val swVarAvatar: String,
    val swVarCover: String,
    val swVarAge: Int,
    val swVarAim: String,
    val swVarTags: List<String>,
    val swVarOnline: Boolean,
    val swVarDistance: String,
    val swVarVip: Boolean = false,
    val swVarSex: String = "",
    val swVarCovers: List<String> = emptyList(),
    val swVarTurnOns: List<String> = emptyList(),
) : Parcelable

@Parcelize
data class SwTurnOn(
    val swVarName: String,
    val swVarDesc: String,
    val swVarIcon: String,
) : Parcelable

@Parcelize
data class SwPersonDetail(
    val swVarCard: SwPersonCard,
    val swVarSign: String,
    val swVarCity: String,
    val swVarProfession: String,
    val swVarHeight: String = "",
    val swVarWeight: String = "",
    val swVarAimLines: List<String> = emptyList(),
    val swVarTurnOnItems: List<SwTurnOn> = emptyList(),
) : Parcelable

@Parcelize
data class SwProfileSnapshot(
    val swVarNickname: String = "",
    val swVarAvatar: String = "",
    val swVarVip: Boolean = false,
    val swVarWlmCount: Int = 0,
    val swVarFlashCount: Int = 0,
    val swVarFreeFlash: Int = 0,
    val swVarUsedFlash: Boolean = false,
    val swVarUserId: String = "",
    val swVarEmail: String = "",
    val swVarAge: String = "",
    val swVarSex: String = "",
    val swVarVipExpire: String = "",
    val swVarVisitorCount: Int = 0,
    val swVarPhotoCount: Int = 0,
    val swVarVideoCount: Int = 0,
    val swVarPremiumSeconds: Long = 0,
    val swVarSign: String = "",
    val swVarTags: List<String> = emptyList(),
    val swVarTurnOns: List<String> = emptyList(),
    val swVarCovers: List<String> = emptyList(),
    val swVarHeight: String = "",
    val swVarWeight: String = "",
    val swVarCity: String = "",
    val swVarAim: String = "",
) : Parcelable

@Parcelize
data class SwBlockedPerson(
    val swVarUserId: String,
    val swVarNickname: String,
    val swVarAvatar: String,
    val swVarRelationId: String,
) : Parcelable

@Parcelize
data class SwThreadItem(
    val swVarUserId: String,
    val swVarRelationId: String,
    val swVarNickname: String,
    val swVarAvatar: String,
    val swVarLastMessage: String,
    val swVarOnline: Boolean,
) : Parcelable

@Parcelize
data class SwChatItem(
    val swVarId: String,
    val swVarMine: Boolean,
    val swVarBody: String,
    val swVarKind: String = "Text",
    val swVarCover: String = "",
) : Parcelable

data class SwIncomingChat(
    val swVarRelationId: String,
    val swVarItem: SwChatItem,
)

@Parcelize
data class SwProductOffer(
    val swVarProductId: String,
    val swVarTplId: String,
    val swVarTitle: String,
    val swVarPrice: String,
    val swVarCount: String,
    val swVarDayPrice: String = "",
    val swVarDefault: Boolean = false,
) : Parcelable

@Parcelize
enum class SwOpenFrom : Parcelable {
    Home,
    Visitor,
    Self,
    SwChat,
    Likes,
}

data class SwPayChannel(
    val swVarId: String,
    val swVarName: String,
    val swVarCode: String,
    val swVarGoogle: Boolean,
)

data class SwPrivilege(
    val swVarTitle: String,
    val swVarRemark: String,
)

data class SwPayCatalog(
    val swVarOffers: List<SwProductOffer> = emptyList(),
    val swVarPrivileges: List<SwPrivilege> = emptyList(),
    val swVarChannels: List<SwPayChannel> = emptyList(),
)

data class SwVisitorRow(
    val swVarUserId: String,
    val swVarNickname: String,
    val swVarAvatar: String,
    val swVarAge: String,
    val swVarTimes: Int,
)

data class SwReportReason(
    val swVarType: String,
    val swVarName: String,
)

data class SwAppUpdate(
    val swVarForce: Boolean,
    val swVarVersion: String,
    val swVarNotes: String,
    val swVarUrl: String,
)

data class SwHomeBundle(
    val swVarPeople: List<SwPersonCard>,
    val swVarProfile: SwProfileSnapshot,
    val swVarFavorites: List<String>,
)

sealed interface SwActionResult {
    data object SwOk : SwActionResult
    data class SwMatched(val swVarRelationId: String) : SwActionResult
    data class SwNeedPay(val swVarCode: Int) : SwActionResult
    data class SwFailed(val swVarMessage: String, val swVarCode: Int = 0) : SwActionResult
}
