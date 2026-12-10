package com.shallwe.net.model

import com.squareup.moshi.Json
data class SwSendMessageBean(
    @Json(name = "msgId")
    val swVarMsgId: String? = "",
    @Json(name = "turnOnsGuide")
    val swVarTurnOnsGuide: String?,
    @Json(name = "chatterProfit")
    val swVarChatterProfit: String?,
)
