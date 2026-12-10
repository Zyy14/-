package com.whispr.net.model

import com.google.gson.annotations.SerializedName
import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@JsonClass(generateAdapter = true)
@Parcelize
data class SwUnlockBean(
    @SerializedName("timestamp")
    @Json(name = "timestamp")
    val swVarTimestamp: Long?,
    @SerializedName("ppPrice")
    @Json(name = "ppPrice")
    val swVarPpPrice: Double?,
    @SerializedName("pvPrice")
    @Json(name = "pvPrice")
    val swVarPvPrice: Double?,
    @SerializedName("timestamps")
    @Json(name = "timestamps")
    val swVarTimestamps: List<Long>?,
): Parcelable