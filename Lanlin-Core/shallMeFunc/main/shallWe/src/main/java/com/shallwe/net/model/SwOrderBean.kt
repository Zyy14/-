package com.shallwe.net.model

import com.squareup.moshi.Json
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
data class SwOrderBean(
    @Json(name = "bizId")
    val swVarBizId: String? = "",
    @Json(name = "purchaseToken")
    val swVarPurchaseToken: String? = "",
    @Json(name = "content")
    val swVarContent: SwUPayModel? = null,
    @Json(name = "contentString")
    val swVarContentString: String? = ""
): Parcelable

@Parcelize
data class SwUPayModel(
    @Json(name = "orderNo")
    val swVarOrderNo: String?,
    @Json(name = "payUrl")
    val swVarPayUrl: String?,

    @Json(name = "count")
    val swVarCount: String?,
    @Json(name = "payAmount")
    val swVarPayAmount: String?,
    @Json(name = "tplId")
    val swVarTplId: String?,
    @Json(name = "tplType")
    val swVarTplType: String?,
    @Json(name = "recharges")
    val swVarRecharges: List<SwUPModel>?,
): Parcelable

@Parcelize
data class SwUPModel(
    @Json(name = "bizId")
    val swVarBizId: String?,
    @Json(name = "address")
    val swVarAddress: String?,
    @Json(name = "chainName")
    val swVarChainName: String?,
    @Json(name = "currency")
    val swVarCurrency: String?,
    @Json(name = "orderNo")
    val swVarOrderNo: String?,
    @Json(name = "payOrderNo")
    val swVarPayOrderNo: String?,
    @Json(name = "url")
    val swVarUrl: String?,
): Parcelable