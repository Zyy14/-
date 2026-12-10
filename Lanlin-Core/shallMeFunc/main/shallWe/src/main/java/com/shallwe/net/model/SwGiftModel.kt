package com.shallwe.net.model

import com.squareup.moshi.Json
import android.os.Parcelable
import com.shallwe.net.model.SwChatExtraModel
import kotlinx.parcelize.Parcelize

@Parcelize
data class SwGiftPanelModel(
    @Json(name = "bagVOList")
    val swVarBagVOList: List<SwPackGiftModel>?,
    @Json(name = "giftVOList")
    val swVarGiftVOList: List<SwGiftModel>?,
): Parcelable

@Parcelize
data class SwGiftModel(
    @Json(name = "giftId")
    var swVarGiftId: String?,
    @Json(name = "name")
    var swVarName: String?,
    @Json(name = "icon")
    var swVarIcon: String?,
    @Json(name = "video")
    var swVarVideo: String?,
    @Json(name = "productId")
    var swVarProductId: String?,
    @Json(name = "money")
    var swVarMoney: String?,
): Parcelable {
    @Json(name = "itemType")
    var swVarItemType: String? = ""
    @Json(name = "count")
    var swVarCount: Int? = 0
    @Json(name = "ttl")
    var swVarTtl: Int? = 0
    @Json(name = "sendCount")
    var swVarSendCount: Int? = 1
    @Json(name = "isSelect")
    var swVarIsSelect: Boolean = false
}

@Parcelize
data class SwPackGiftModel(
    @Json(name = "count")
    val swVarCount: Int?,
    @Json(name = "giftVO")
    val swVarGiftVO: SwGiftModel?,
    @Json(name = "itemType")
    val swVarItemType: String,
    @Json(name = "ttl")
    val swVarTtl: Int?
): Parcelable

data class SwPayGiftSendModel(
    @Json(name = "relationId")
    val swVarRelationId: String,
    @Json(name = "gift")
    val swVarGift: SwGiftModel,
    @Json(name = "extra")
    val swVarExtra: SwChatExtraModel
)