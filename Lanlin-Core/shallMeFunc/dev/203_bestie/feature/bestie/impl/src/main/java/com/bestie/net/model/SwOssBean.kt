package com.bestie.net.model
import com.google.gson.annotations.SerializedName
import com.squareup.moshi.JsonClass

import com.squareup.moshi.Json
@JsonClass(generateAdapter = true)
data class SwOssBean(
    @SerializedName("AccessKeyId")
    @Json(name = "AccessKeyId")
    val swVarAccessKeyId: String,
    @SerializedName("AccessKeySecret")
    @Json(name = "AccessKeySecret")
    val swVarAccessKeySecret: String,
    @SerializedName("SecurityToken")
    @Json(name = "SecurityToken")
    val swVarSecurityToken: String,
    @SerializedName("StatusCode")
    @Json(name = "StatusCode")
    val swVarStatusCode: String
)
