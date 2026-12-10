package com.shallwe.net.model
import com.google.gson.annotations.SerializedName

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass
@JsonClass(generateAdapter = true)
data class SwSwipeBean(
    @SerializedName("firstRightPaddle")
    @Json(name = "firstRightPaddle")
    val swVarFirstRightPaddle: String?,//是否历史第一次右划(可选项：True、False)
    @SerializedName("paddleCount")
    @Json(name = "paddleCount")
    val swVarPaddleCount: Int?,//当天剩余划卡次数
    @SerializedName("flashChatCount")
    @Json(name = "flashChatCount")
    val swVarFlashChatCount: Int?,//剩余闪聊次数
    @SerializedName("newFriend")
    @Json(name = "newFriend")
    val swVarNewFriend: String?,//是否互相关注/创建群聊(可选项：True、False)
    @SerializedName("groupId")
    @Json(name = "groupId")
    val swVarGroupId: String?,// 群组ID
    @SerializedName("dislikePopup")
    @Json(name = "dislikePopup")
    val swVarDislikePopup: String?,// 弹窗
    @SerializedName("ratePopupType")
    @Json(name = "ratePopupType")
    val swVarRatePopupType: String?,// 评价弹窗
    @SerializedName("items")
    @Json(name = "items")
    val swVarItems: List<SwSurveyItemModel>?,
    @SerializedName("turnOnsPic")
    @Json(name = "turnOnsPic")
    val swVarTurnOnsPic: String?,
    @SerializedName("turnOnsGuide")
    @Json(name = "turnOnsGuide")
    val swVarTurnOnsGuide: String?,
    @SerializedName("freeFlashChatCount")
    @Json(name = "freeFlashChatCount")
    val swVarFreeFlashChatCount: Int?// 免费FLC标签
)

@JsonClass(generateAdapter = true)
data class SwSurveyItemModel(
    @SerializedName("id")
    @Json(name = "id")
    val swVarId: String,
    @SerializedName("desc")
    @Json(name = "desc")
    val swVarDesc: String,
    @SerializedName("isSelected")
    @Json(name = "isSelected")
    var swVarIsSelected: Boolean = false
)