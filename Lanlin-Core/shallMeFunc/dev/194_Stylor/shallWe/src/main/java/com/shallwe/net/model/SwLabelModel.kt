package com.shallwe.net.model
import com.google.gson.annotations.SerializedName

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
@JsonClass(generateAdapter = true)
data class SwLabelModel(
    @SerializedName("userTag")
    @Json(name = "userTag")
    val swVarUserTag: String? = "",
    @SerializedName("tagType")
    @Json(name = "tagType")
    var swVarTagType: String? = "",
    @SerializedName("tagName")
    @Json(name = "tagName")
    var swVarTagName: String? = "",
    @SerializedName("tagUrl")
    @Json(name = "tagUrl")
    var swVarTagUrl: String? = "",
    @SerializedName("tagDesc")
    @Json(name = "tagDesc")
    var swVarTagDesc: String? = "",
    @SerializedName("isSelect")
    @Json(name = "isSelect")
    var swVarIsSelect: Boolean = false
): Parcelable {

    @SerializedName("icon")
    @Json(name = "icon")
    var swVarIcon: Int? = 0

    override fun toString(): String {
        return swVarTagName.toString()
    }
}