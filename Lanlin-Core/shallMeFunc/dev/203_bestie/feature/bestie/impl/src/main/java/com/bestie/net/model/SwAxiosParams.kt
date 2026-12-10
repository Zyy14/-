package com.bestie.net.model
import com.google.gson.annotations.SerializedName
import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass

@JsonClass(generateAdapter = true)
data class SwAxiosParams(
    @SerializedName("key")
    @Json(name = "key")
    val swVarKey: String?,
    @SerializedName("url")
    @Json(name = "url")
    val swVarUrl: String?,
    @SerializedName("data")
    @Json(name = "data")
    val swVarData: String?,
)

@JsonClass(generateAdapter = true)
data class SwPayParams(
    @SerializedName("productId")
    @Json(name = "productId")
    val swVarProductId: String?,
    @SerializedName("tplName")
    @Json(name = "tplName")
    val swVarTplName: String?,
    @SerializedName("tplId")
    @Json(name = "tplId")
    val swVarTplId: String?,
    @SerializedName("money")
    @Json(name = "money")
    val swVarMoney: String?,
    @SerializedName("rechargeType")
    @Json(name = "rechargeType")
    val swVarRechargeType: String?,
    @SerializedName("isSubEnabled")
    @Json(name = "isSubEnabled")
    val swVarIsSubEnabled: String?,
    @SerializedName("rechargeEntry")
    @Json(name = "rechargeEntry")
    val swVarRechargeEntry: String?,
    @SerializedName("rechargeScenario")
    @Json(name = "rechargeScenario")
    val swVarRechargeScenario: String?,
)