package com.shallwe.net.model

import com.squareup.moshi.Json
data class SwCoverBean(
    @Json(name = "cover")
    var swVarCover: String?,
    @Json(name = "isSelect")
    var swVarIsSelect: Boolean = false
)