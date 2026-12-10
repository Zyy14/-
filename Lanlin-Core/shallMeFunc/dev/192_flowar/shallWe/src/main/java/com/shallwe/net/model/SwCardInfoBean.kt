package com.shallwe.net.model

import com.squareup.moshi.Json
data class SwCardInfoBean(
    @Json(name = "paddleCount")
    val swVarPaddleCount: Int,// 当天剩余划卡次数
    @Json(name = "maxCount")
    val swVarMaxCount: Int,// 当天剩余划卡次数
    @Json(name = "flashChatCount")
    val swVarFlashChatCount: Int,// 剩余闪聊次数
)
