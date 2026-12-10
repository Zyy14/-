package com.shallwe.net.model

import com.squareup.moshi.Json
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
data class SwUnlockBean(
    @Json(name = "timestamp")
    val swVarTimestamp: Long?,
    @Json(name = "ppPrice")
    val swVarPpPrice: Double?,
    @Json(name = "pvPrice")
    val swVarPvPrice: Double?,
    @Json(name = "timestamps")
    val swVarTimestamps: List<Long>?,
): Parcelable