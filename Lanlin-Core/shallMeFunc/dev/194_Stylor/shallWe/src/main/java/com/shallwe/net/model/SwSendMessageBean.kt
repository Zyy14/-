package com.shallwe.net.model
import com.google.gson.annotations.SerializedName

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass
@JsonClass(generateAdapter = true)
data class SwSendMessageBean(
    @SerializedName("msgId")
    @Json(name = "msgId")
    val swVarMsgId: String? = "",
    @SerializedName("turnOnsGuide")
    @Json(name = "turnOnsGuide")
    val swVarTurnOnsGuide: String?,
    @SerializedName("chatterProfit")
    @Json(name = "chatterProfit")
    val swVarChatterProfit: String?,
)
