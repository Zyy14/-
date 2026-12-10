package com.shallwe.net.model
import com.google.gson.annotations.SerializedName

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass
@JsonClass(generateAdapter = true)
data class SwCoverBean(
    @SerializedName("cover")
    @Json(name = "cover")
    var swVarCover: String?,
    @SerializedName("isSelect")
    @Json(name = "isSelect")
    var swVarIsSelect: Boolean = false
)