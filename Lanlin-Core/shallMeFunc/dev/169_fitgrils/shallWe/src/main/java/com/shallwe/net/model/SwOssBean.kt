package com.shallwe.net.model

import com.squareup.moshi.Json
data class SwOssBean(
    @Json(name = "AccessKeyId")
    val swVarAccessKeyId: String,
    @Json(name = "AccessKeySecret")
    val swVarAccessKeySecret: String,
    @Json(name = "SecurityToken")
    val swVarSecurityToken: String,
    @Json(name = "StatusCode")
    val swVarStatusCode: String
)
