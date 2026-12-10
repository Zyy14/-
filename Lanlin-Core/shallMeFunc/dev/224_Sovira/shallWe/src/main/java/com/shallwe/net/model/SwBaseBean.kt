package com.shallwe.net.model

import com.squareup.moshi.Json
data class SwBaseBean<T>(
    @Json(name = "code")
    var swVarCode: Int? = 0,
    @Json(name = "data")
    var swVarData: T? = null,
    @Json(name = "message")
    var swVarMessage: String? = null,
) {
    fun swFuncIsSuccess(): Boolean {
        return swVarCode == 200
    }
}

