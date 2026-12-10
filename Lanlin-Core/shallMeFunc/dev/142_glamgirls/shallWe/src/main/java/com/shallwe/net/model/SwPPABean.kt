package com.shallwe.net.model
import com.google.gson.annotations.SerializedName

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass
import android.os.Parcelable
import com.shallwe.net.ext.SwAuditStatus
import kotlinx.parcelize.Parcelize


@Parcelize
@JsonClass(generateAdapter = true)
data class SwPPABean(
    @SerializedName("albumId")
    @Json(name = "albumId")
    val swVarAlbumId: String? = "",
    @SerializedName("albumType")
    @Json(name = "albumType")
    var swVarAlbumType: String? = PHOTO,
    @SerializedName("albumUrl")
    @Json(name = "albumUrl")
    var swVarAlbumUrl: String? = "",
    @SerializedName("videoCover")
    @Json(name = "videoCover")
    val swVarVideoCover: String? = "",
    @SerializedName("albumStatus")
    @Json(name = "albumStatus")
    val swVarAlbumStatus: String? = SwAuditStatus.WAIT,
    @SerializedName("videoSeconds")
    @Json(name = "videoSeconds")
    var swVarVideoSeconds: Long = 0,
    @SerializedName("localPath")
    @Json(name = "localPath")
    var swVarLocalPath: String? = "",
    @SerializedName("isSelect")
    @Json(name = "isSelect")
    var swVarIsSelect: Boolean = false,
    @SerializedName("isEdit")
    @Json(name = "isEdit")
    var swVarIsEdit: Boolean = false,
    @SerializedName("isSend")
    @Json(name = "isSend")
    var swVarIsSend: Boolean = false,
    @SerializedName("ttl")
    @Json(name = "ttl")
    var swVarTtl: Long? = 0,
) : Parcelable {

    companion object {
        const val PHOTO = "Photo"
        const val VIDEO = "Video"
    }
}

@JsonClass(generateAdapter = true)
data class SwPPATypeBean(
    @SerializedName("type")
    @Json(name = "type")
    val swVarType: String,
    @SerializedName("url")
    @Json(name = "url")
    var swVarUrl: String?,
    @SerializedName("count")
    @Json(name = "count")
    var swVarCount: Int
)
