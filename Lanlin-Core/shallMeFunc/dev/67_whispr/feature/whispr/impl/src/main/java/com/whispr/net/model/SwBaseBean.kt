package com.whispr.net.model

import com.google.gson.annotations.SerializedName
import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass

@JsonClass(generateAdapter = true)
data class SwBaseBean<T>(
    @SerializedName("code")
    @Json(name = "code")
    var swVarCode: Int? = 0,
    @SerializedName("data")
    @Json(name = "data")
    var swVarData: T? = null,
    @SerializedName("message")
    @Json(name = "message")
    var swVarMessage: String? = null,
) {
    fun swFuncIsSuccess(): Boolean {
        return swVarCode == 200
    }
}

