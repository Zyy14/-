package com.shallwe.net.model
import com.google.gson.annotations.SerializedName

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
@JsonClass(generateAdapter = true)
data class SwConfigInfoBean(
    @SerializedName("matchSucMessages")
    @Json(name = "matchSucMessages")
    val swVarMatchSucMessages: List<String>?,
    @SerializedName("destroyPpvTime")
    @Json(name = "destroyPpvTime")
    val swVarDestroyPpvTime: Int?,
    @SerializedName("exTtl")
    @Json(name = "exTtl")
    val swVarExTtl: Int? = 60,
    @SerializedName("exCount")
    @Json(name = "exCount")
    val swVarExCount: Int? = 10,
): Parcelable
