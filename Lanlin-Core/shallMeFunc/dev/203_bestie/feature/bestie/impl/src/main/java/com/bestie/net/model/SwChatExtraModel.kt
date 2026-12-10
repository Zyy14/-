package com.bestie.net.model
import com.google.gson.annotations.SerializedName
import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass

@JsonClass(generateAdapter = true)
open class SwChatExtraModel(
    @SerializedName("userId2")
    @Json(name = "userId2")
    var swVarUserId2: String? = "",
    @SerializedName("name2")
    @Json(name = "name2")
    var swVarName2: String? = "",
    @SerializedName("headPic2")
    @Json(name = "headPic2")
    var swVarHeadPic2: String? = "",
    @SerializedName("source")
    @Json(name = "source")
    var swVarSource: String? = "",
    @SerializedName("userId1")
    @Json(name = "userId1")
    var swVarUserId1: String? = "",
    @SerializedName("name1")
    @Json(name = "name1")
    var swVarName1: String? = "",
    @SerializedName("headPic1")
    @Json(name = "headPic1")
    var swVarHeadPic1: String? = "",
    @SerializedName("tzId1")
    @Json(name = "tzId1")
    var swVarTzId1: String? = "",
    @SerializedName("isPrivate")
    @Json(name = "isPrivate")
    var swVarIsPrivate: String? = "",
    @SerializedName("albumId")
    @Json(name = "albumId")
    var swVarAlbumId: String? = "",
    @SerializedName("msgId")
    @Json(name = "msgId")
    var swVarMsgId: String? = "",
)
