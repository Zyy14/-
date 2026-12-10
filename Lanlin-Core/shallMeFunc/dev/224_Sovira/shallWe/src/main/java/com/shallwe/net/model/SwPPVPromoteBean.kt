package com.shallwe.net.model

import com.squareup.moshi.Json
data class SwPPVPromoteBean(
    @Json(name = "ppVO")
    val swVarPpVO: SwPPVPromoteItemBean?,
    @Json(name = "pvVO")
    val swVarPvVO: SwPPVPromoteItemBean?,
)

data class SwPPVPromoteItemBean(
    @Json(name = "productId")
    val swVarProductId: String,
    @Json(name = "tplId")
    val swVarTplId: Int,
    @Json(name = "tplName")
    val swVarTplName: String,
    @Json(name = "cnt")
    val swVarCnt: Int,
    @Json(name = "amount")
    val swVarAmount: String,
    @Json(name = "rawAmount")
    val swVarRawAmount: String,
    @Json(name = "discountInfo")
    val swVarDiscountInfo: String,
    @Json(name = "ttl")
    val swVarTtl: Int? = 0,
)
