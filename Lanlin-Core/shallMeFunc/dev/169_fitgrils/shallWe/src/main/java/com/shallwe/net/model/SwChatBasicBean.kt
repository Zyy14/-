package com.shallwe.net.model

import com.squareup.moshi.Json
import android.os.Parcelable
import com.shallwe.net.ext.safe2Long
import kotlinx.parcelize.Parcelize

@Parcelize
data class SwChatBasicBean(
    @Json(name = "blacklist")
    val swVarBlacklist: String?,
    @Json(name = "matchSource")
    val swVarMatchSource: String? = "",
    @Json(name = "friendUser")
    val swVarFriendUser: SwUserInfoBean?,
    @Json(name = "user")
    val swVarUser: SwUserInfoBean?,
    @Json(name = "turnOnsTags")
    val swVarTurnOnsTags: List<String>?,
    @Json(name = "unlockAlbums2")
    val swVarUnlockAlbums2: List<SwSysPPVBean>?,
    @Json(name = "userMsgCnt")
    val swVarUserMsgCnt: Int = 0,
    @Json(name = "unlockAlbums")
    val swVarUnlockAlbums: List<SwChatPublicPhotoBean>? = listOf()
): Parcelable

@Parcelize
data class SwChatPublicPhotoBean(
    @Json(name = "id")
    val swVarId: Int,
    @Json(name = "albumId")
    val swVarAlbumId: Int,
    @Json(name = "albumStatus")
    var swVarAlbumStatus: String,
    @Json(name = "albumUrl")
    val swVarAlbumUrl: String?
): Parcelable

@Parcelize
data class SwSysPPVBean(
    @Json(name = "id")
    var swVarId: Int? = 0,
    @Json(name = "albumId")
    var swVarAlbumId: String? = "",
    @Json(name = "albumType")
    var swVarAlbumType: String? = "",
    @Json(name = "albumUrl")
    var swVarAlbumUrl: String? = "",
    @Json(name = "videoCover")
    var swVarVideoCover: String? = "",
    @Json(name = "albumStatus")
    var swVarAlbumStatus: String? = "",
    @Json(name = "videoSeconds")
    var swVarVideoSeconds: Long? = 0,
    @Json(name = "ttl")
    var swVarTtl: Long? = 0,
): Parcelable {

    fun isLocked() = swVarAlbumStatus != "Unlock"
    fun isExpired() = swVarAlbumStatus == "Unlock" && (swVarTtl.safe2Long() - System.currentTimeMillis()) <= 0
}

