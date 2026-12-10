package com.whispr.net.model

import com.google.gson.annotations.SerializedName
import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@JsonClass(generateAdapter = true)
@Parcelize
data class SwInterestBean(
    @SerializedName("hobbyTag")
    @Json(name = "hobbyTag")
    val swVarHobbyTag: String,
    @SerializedName("hobbyTagName")
    @Json(name = "hobbyTagName")
    var swVarHobbyTagName: String,
    @SerializedName("isSelect")
    @Json(name = "isSelect")
    var swVarIsSelect: Boolean = false
): Parcelable {
    override fun toString(): String {
        return swVarHobbyTagName
    }
}
