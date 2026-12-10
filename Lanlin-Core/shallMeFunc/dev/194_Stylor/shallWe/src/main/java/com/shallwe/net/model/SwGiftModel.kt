package com.shallwe.net.model
import com.google.gson.annotations.SerializedName

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass
import android.os.Parcelable
import com.shallwe.net.model.SwChatExtraModel
import kotlinx.parcelize.Parcelize

@Parcelize
@JsonClass(generateAdapter = true)
data class SwGiftPanelModel(
    @SerializedName("bagVOList")
    @Json(name = "bagVOList")
    val swVarBagVOList: List<SwPackGiftModel>?,
    @SerializedName("giftVOList")
    @Json(name = "giftVOList")
    val swVarGiftVOList: List<SwGiftModel>?,
): Parcelable

@Parcelize
@JsonClass(generateAdapter = true)
data class SwGiftModel(
    @SerializedName("giftId")
    @Json(name = "giftId")
    var swVarGiftId: String?,
    @SerializedName("name")
    @Json(name = "name")
    var swVarName: String?,
    @SerializedName("icon")
    @Json(name = "icon")
    var swVarIcon: String?,
    @SerializedName("video")
    @Json(name = "video")
    var swVarVideo: String?,
    @SerializedName("productId")
    @Json(name = "productId")
    var swVarProductId: String?,
    @SerializedName("money")
    @Json(name = "money")
    var swVarMoney: String?,
): Parcelable {
    @SerializedName("itemType")
    @Json(name = "itemType")
    var swVarItemType: String? = ""
    @SerializedName("count")
    @Json(name = "count")
    var swVarCount: Int? = 0
    @SerializedName("ttl")
    @Json(name = "ttl")
    var swVarTtl: Int? = 0
    @SerializedName("sendCount")
    @Json(name = "sendCount")
    var swVarSendCount: Int? = 1
    @SerializedName("isSelect")
    @Json(name = "isSelect")
    var swVarIsSelect: Boolean = false
}

@Parcelize
@JsonClass(generateAdapter = true)
data class SwPackGiftModel(
    @SerializedName("count")
    @Json(name = "count")
    val swVarCount: Int?,
    @SerializedName("giftVO")
    @Json(name = "giftVO")
    val swVarGiftVO: SwGiftModel?,
    @SerializedName("itemType")
    @Json(name = "itemType")
    val swVarItemType: String,
    @SerializedName("ttl")
    @Json(name = "ttl")
    val swVarTtl: Int?
): Parcelable

@JsonClass(generateAdapter = true)
data class SwPayGiftSendModel(
    @SerializedName("relationId")
    @Json(name = "relationId")
    val swVarRelationId: String,
    @SerializedName("gift")
    @Json(name = "gift")
    val swVarGift: SwGiftModel,
    @SerializedName("extra")
    @Json(name = "extra")
    val swVarExtra: SwChatExtraModel
)