package com.bestie.net.model
import com.google.gson.annotations.SerializedName
import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass

import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
@JsonClass(generateAdapter = true)
data class SwOnlineBean(
    @SerializedName("onlineId")
    @Json(name = "onlineId")
    val swVarOnlineId: String,
): Parcelable
