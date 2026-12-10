package com.shallwe.net.model

import com.squareup.moshi.Json
data class SwPhotoEditBean(
    @Json(name = "path")
    var swVarPath: String = "",
    @Json(name = "url")
    var swVarUrl: String = "",
    @Json(name = "status")
    var swVarStatus: String = "",
    @Json(name = "icon")
    var swVarIcon: String = "",
    @Json(name = "content")
    var swVarContent: String = "",
    @Json(name = "updateComplete")
    var swVarUpdateComplete: Boolean = false
) {
    fun isEmpty(): Boolean {
        return swVarPath.isEmpty() && swVarUrl.isEmpty()
    }
    fun clear() {
        swVarPath = ""
        swVarUrl = ""
        swVarStatus = ""
    }
}