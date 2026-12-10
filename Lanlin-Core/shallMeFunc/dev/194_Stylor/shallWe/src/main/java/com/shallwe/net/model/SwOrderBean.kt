package com.shallwe.net.model
import com.google.gson.annotations.SerializedName

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
@JsonClass(generateAdapter = true)
data class SwOrderBean(
    @SerializedName("bizId")
    @Json(name = "bizId")
    val swVarBizId: String? = "",
    @SerializedName("purchaseToken")
    @Json(name = "purchaseToken")
    val swVarPurchaseToken: String? = "",
    @SerializedName("content")
    @Json(name = "content")
    val swVarContent: SwUPayModel? = null,
    @SerializedName("contentString")
    @Json(name = "contentString")
    val swVarContentString: String? = ""
): Parcelable

@Parcelize
@JsonClass(generateAdapter = true)
data class SwUPayModel(
    @SerializedName("orderNo")
    @Json(name = "orderNo")
    val swVarOrderNo: String?,
    @SerializedName("payUrl")
    @Json(name = "payUrl")
    val swVarPayUrl: String?,

    @SerializedName("count")
    @Json(name = "count")
    val swVarCount: String?,
    @SerializedName("payAmount")
    @Json(name = "payAmount")
    val swVarPayAmount: String?,
    @SerializedName("tplId")
    @Json(name = "tplId")
    val swVarTplId: String?,
    @SerializedName("tplType")
    @Json(name = "tplType")
    val swVarTplType: String?,
    @SerializedName("recharges")
    @Json(name = "recharges")
    val swVarRecharges: List<SwUPModel>?,
): Parcelable

@Parcelize
@JsonClass(generateAdapter = true)
data class SwUPModel(
    @SerializedName("bizId")
    @Json(name = "bizId")
    val swVarBizId: String?,
    @SerializedName("address")
    @Json(name = "address")
    val swVarAddress: String?,
    @SerializedName("chainName")
    @Json(name = "chainName")
    val swVarChainName: String?,
    @SerializedName("currency")
    @Json(name = "currency")
    val swVarCurrency: String?,
    @SerializedName("orderNo")
    @Json(name = "orderNo")
    val swVarOrderNo: String?,
    @SerializedName("payOrderNo")
    @Json(name = "payOrderNo")
    val swVarPayOrderNo: String?,
    @SerializedName("url")
    @Json(name = "url")
    val swVarUrl: String?,
): Parcelable