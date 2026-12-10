package com.shallwe.net.model

import com.squareup.moshi.Json
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
data class SwConfigInfoBean(
    @Json(name = "matchSucMessages")
    val swVarMatchSucMessages: List<String>?,
    @Json(name = "destroyPpvTime")
    val swVarDestroyPpvTime: Int?,
    @Json(name = "exTtl")
    val swVarExTtl: Int? = 60,
    @Json(name = "exCount")
    val swVarExCount: Int? = 10,
): Parcelable
