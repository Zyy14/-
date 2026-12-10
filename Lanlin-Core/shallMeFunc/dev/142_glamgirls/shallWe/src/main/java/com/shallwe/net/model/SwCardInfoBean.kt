package com.shallwe.net.model
import com.google.gson.annotations.SerializedName

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass
@JsonClass(generateAdapter = true)
data class SwCardInfoBean(
    @SerializedName("paddleCount")
    @Json(name = "paddleCount")
    val swVarPaddleCount: Int,// 当天剩余划卡次数
    @SerializedName("maxCount")
    @Json(name = "maxCount")
    val swVarMaxCount: Int,// 当天剩余划卡次数
    @SerializedName("flashChatCount")
    @Json(name = "flashChatCount")
    val swVarFlashChatCount: Int,// 剩余闪聊次数
)
