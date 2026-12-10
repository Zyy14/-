package com.shallwe.net.model

import com.squareup.moshi.Json
data class SwSwipeBean(
    @Json(name = "firstRightPaddle")
    val swVarFirstRightPaddle: String?,//是否历史第一次右划(可选项：True、False)
    @Json(name = "paddleCount")
    val swVarPaddleCount: Int?,//当天剩余划卡次数
    @Json(name = "flashChatCount")
    val swVarFlashChatCount: Int?,//剩余闪聊次数
    @Json(name = "newFriend")
    val swVarNewFriend: String?,//是否互相关注/创建群聊(可选项：True、False)
    @Json(name = "groupId")
    val swVarGroupId: String?,// 群组ID
    @Json(name = "dislikePopup")
    val swVarDislikePopup: String?,// 弹窗
    @Json(name = "ratePopupType")
    val swVarRatePopupType: String?,// 评价弹窗
    @Json(name = "items")
    val swVarItems: List<SwSurveyItemModel>?,
    @Json(name = "turnOnsPic")
    val swVarTurnOnsPic: String?,
    @Json(name = "turnOnsGuide")
    val swVarTurnOnsGuide: String?,
    @Json(name = "freeFlashChatCount")
    val swVarFreeFlashChatCount: Int?// 免费FLC标签
)

data class SwSurveyItemModel(
    @Json(name = "id")
    val swVarId: String,
    @Json(name = "desc")
    val swVarDesc: String,
    @Json(name = "isSelected")
    var swVarIsSelected: Boolean = false
)