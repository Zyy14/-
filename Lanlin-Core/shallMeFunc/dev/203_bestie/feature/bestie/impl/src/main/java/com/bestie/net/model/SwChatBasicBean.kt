package com.bestie.net.model
import com.google.gson.annotations.SerializedName
import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass

import android.os.Parcelable
import com.bestie.net.ext.safe2Long
import kotlinx.parcelize.Parcelize

@Parcelize
@JsonClass(generateAdapter = true)
data class SwChatBasicBean(
    @SerializedName("blacklist")
    @Json(name = "blacklist")
    val swVarBlacklist: String?,
    @SerializedName("matchSource")
    @Json(name = "matchSource")
    val swVarMatchSource: String? = "",
    @SerializedName("friendUser")
    @Json(name = "friendUser")
    val swVarFriendUser: SwUserInfoBean?,
    @SerializedName("user")
    @Json(name = "user")
    val swVarUser: SwUserInfoBean?,
    @SerializedName("turnOnsTags")
    @Json(name = "turnOnsTags")
    val swVarTurnOnsTags: List<String>?,
    @SerializedName("unlockAlbums2")
    @Json(name = "unlockAlbums2")
    val swVarUnlockAlbums2: List<SwSysPPVBean>?,
    @SerializedName("userMsgCnt")
    @Json(name = "userMsgCnt")
    val swVarUserMsgCnt: Int = 0,
    @SerializedName("unlockAlbums")
    @Json(name = "unlockAlbums")
    val swVarUnlockAlbums: List<SwChatPublicPhotoBean>? = listOf()
): Parcelable

@Parcelize
@JsonClass(generateAdapter = true)
data class SwChatPublicPhotoBean(
    @SerializedName("id")
    @Json(name = "id")
    val swVarId: Int,
    @SerializedName("albumId")
    @Json(name = "albumId")
    val swVarAlbumId: Int,
    @SerializedName("albumStatus")
    @Json(name = "albumStatus")
    var swVarAlbumStatus: String,
    @SerializedName("albumUrl")
    @Json(name = "albumUrl")
    val swVarAlbumUrl: String?
): Parcelable

@Parcelize
@JsonClass(generateAdapter = true)
data class SwSysPPVBean(
    @SerializedName("id")
    @Json(name = "id")
    var swVarId: Int? = 0,
    @SerializedName("albumId")
    @Json(name = "albumId")
    var swVarAlbumId: String? = "",
    @SerializedName("albumType")
    @Json(name = "albumType")
    var swVarAlbumType: String? = "",
    @SerializedName("albumUrl")
    @Json(name = "albumUrl")
    var swVarAlbumUrl: String? = "",
    @SerializedName("videoCover")
    @Json(name = "videoCover")
    var swVarVideoCover: String? = "",
    @SerializedName("albumStatus")
    @Json(name = "albumStatus")
    var swVarAlbumStatus: String? = "",
    @SerializedName("videoSeconds")
    @Json(name = "videoSeconds")
    var swVarVideoSeconds: Long? = 0,
    @SerializedName("ttl")
    @Json(name = "ttl")
    var swVarTtl: Long? = 0,
): Parcelable {

    fun swFuncIsLocked() = swVarAlbumStatus != "Unlock"
    fun swFuncIsExpired() = swVarAlbumStatus == "Unlock" && (swVarTtl.safe2Long() - System.currentTimeMillis()) <= 0
}

