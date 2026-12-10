package com.shallwe.net.model
import com.google.gson.annotations.SerializedName

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
@JsonClass(generateAdapter = true)
data class SwTagBean(
    @SerializedName("tag")
    @Json(name = "tag")
    val swVarTag: String? = "",
    @SerializedName("tagName")
    @Json(name = "tagName")
    val swVarTagName: String? = "",
    @SerializedName("isSelect")
    @Json(name = "isSelect")
    var swVarIsSelect: Boolean = false
): Parcelable
