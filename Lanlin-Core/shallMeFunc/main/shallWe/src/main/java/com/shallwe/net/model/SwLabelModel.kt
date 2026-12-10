package com.shallwe.net.model

import com.squareup.moshi.Json
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
data class SwLabelModel(
    @Json(name = "userTag")
    val swVarUserTag: String? = "",
    @Json(name = "tagType")
    var swVarTagType: String? = "",
    @Json(name = "tagName")
    var swVarTagName: String? = "",
    @Json(name = "tagUrl")
    var swVarTagUrl: String? = "",
    @Json(name = "tagDesc")
    var swVarTagDesc: String? = "",
    @Json(name = "isSelect")
    var swVarIsSelect: Boolean = false
): Parcelable {

    @Json(name = "icon")
    var swVarIcon: Int? = 0

    override fun toString(): String {
        return swVarTagName.toString()
    }
}