package com.bestie.net.model
import com.google.gson.annotations.SerializedName
import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass

@JsonClass(generateAdapter = true)
data class SwDestroyCheckBean(
    @SerializedName("msg")
    @Json(name = "msg")
    val swVarMsg: String,
)
