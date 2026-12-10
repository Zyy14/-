package com.shallwe.net.model

import com.squareup.moshi.Json
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
data class SwTagBean(
    @Json(name = "tag")
    val swVarTag: String? = "",
    @Json(name = "tagName")
    val swVarTagName: String? = "",
    @Json(name = "isSelect")
    var swVarIsSelect: Boolean = false
): Parcelable
