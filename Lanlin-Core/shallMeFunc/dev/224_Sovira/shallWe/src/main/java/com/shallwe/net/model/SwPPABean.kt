package com.shallwe.net.model

import com.squareup.moshi.Json
import android.os.Parcelable
import com.shallwe.net.ext.SwAuditStatus
import kotlinx.parcelize.Parcelize


@Parcelize
data class SwPPABean(
    @Json(name = "albumId")
    val swVarAlbumId: String? = "",
    @Json(name = "albumType")
    var swVarAlbumType: String? = PHOTO,
    @Json(name = "albumUrl")
    var swVarAlbumUrl: String? = "",
    @Json(name = "videoCover")
    val swVarVideoCover: String? = "",
    @Json(name = "albumStatus")
    val swVarAlbumStatus: String? = SwAuditStatus.WAIT,
    @Json(name = "videoSeconds")
    var swVarVideoSeconds: Long = 0,
    @Json(name = "localPath")
    var swVarLocalPath: String? = "",
    @Json(name = "isSelect")
    var swVarIsSelect: Boolean = false,
    @Json(name = "isEdit")
    var swVarIsEdit: Boolean = false,
    @Json(name = "isSend")
    var swVarIsSend: Boolean = false,
    @Json(name = "ttl")
    var swVarTtl: Long? = 0,
) : Parcelable {

    companion object {
        const val PHOTO = "Photo"
        const val VIDEO = "Video"
    }
}

data class SwPPATypeBean(
    @Json(name = "type")
    val swVarType: String,
    @Json(name = "url")
    var swVarUrl: String?,
    @Json(name = "count")
    var swVarCount: Int
)
