package com.shallwe.net.model

import com.squareup.moshi.Json
data class SwAxiosParams(val key: String?, val url: String?, val data: String?)

data class SwPayParams(
    @Json(name = "productId")
    val swVarProductId: String?,
    @Json(name = "tplName")
    val swVarTplName: String?,
    @Json(name = "tplId")
    val swVarTplId: String?,
    @Json(name = "money")
    val swVarMoney: String?,
    @Json(name = "rechargeType")
    val swVarRechargeType: String?,
    @Json(name = "isSubEnabled")
    val swVarIsSubEnabled: String?,
    @Json(name = "rechargeEntry")
    val swVarRechargeEntry: String?,
    @Json(name = "rechargeScenario")
    val swVarRechargeScenario: String?,
)