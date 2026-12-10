package com.shallwe.net.model
import com.google.gson.annotations.SerializedName

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass
@JsonClass(generateAdapter = true)
data class SwPPVPromoteBean(
    @SerializedName("ppVO")
    @Json(name = "ppVO")
    val swVarPpVO: SwPPVPromoteItemBean?,
    @SerializedName("pvVO")
    @Json(name = "pvVO")
    val swVarPvVO: SwPPVPromoteItemBean?,
)

@JsonClass(generateAdapter = true)
data class SwPPVPromoteItemBean(
    @SerializedName("productId")
    @Json(name = "productId")
    val swVarProductId: String,
    @SerializedName("tplId")
    @Json(name = "tplId")
    val swVarTplId: Int,
    @SerializedName("tplName")
    @Json(name = "tplName")
    val swVarTplName: String,
    @SerializedName("cnt")
    @Json(name = "cnt")
    val swVarCnt: Int,
    @SerializedName("amount")
    @Json(name = "amount")
    val swVarAmount: String,
    @SerializedName("rawAmount")
    @Json(name = "rawAmount")
    val swVarRawAmount: String,
    @SerializedName("discountInfo")
    @Json(name = "discountInfo")
    val swVarDiscountInfo: String,
    @SerializedName("ttl")
    @Json(name = "ttl")
    val swVarTtl: Int? = 0,
)
