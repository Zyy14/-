package com.shallwe.net.model

import com.squareup.moshi.Json
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
data class SwInterestBean(
    @Json(name = "hobbyTag")
    val swVarHobbyTag: String,
    @Json(name = "hobbyTagName")
    var swVarHobbyTagName: String,
    @Json(name = "isSelect")
    var swVarIsSelect: Boolean = false
): Parcelable {
    override fun toString(): String {
        return swVarHobbyTagName
    }
}
