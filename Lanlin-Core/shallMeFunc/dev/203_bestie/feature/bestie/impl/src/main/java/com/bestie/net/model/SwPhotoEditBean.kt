package com.bestie.net.model
import com.google.gson.annotations.SerializedName
import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass

@JsonClass(generateAdapter = true)
data class SwPhotoEditBean(
    @SerializedName("path")
    @Json(name = "path")
    var swVarPath: String = "",
    @SerializedName("url")
    @Json(name = "url")
    var swVarUrl: String = "",
    @SerializedName("status")
    @Json(name = "status")
    var swVarStatus: String = "",
    @SerializedName("icon")
    @Json(name = "icon")
    var swVarIcon: String = "",
    @SerializedName("content")
    @Json(name = "content")
    var swVarContent: String = "",
    @SerializedName("updateComplete")
    @Json(name = "updateComplete")
    var swVarUpdateComplete: Boolean = false
) {
    fun swFuncIsEmpty(): Boolean {
        return swVarPath.isEmpty() && swVarUrl.isEmpty()
    }
    fun swFuncClear() {
        swVarPath = ""
        swVarUrl = ""
        swVarStatus = ""
    }
}