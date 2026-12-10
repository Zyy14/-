package com.shallwe.net.model

import com.squareup.moshi.Json
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
data class SwLookingForBean(
    @Json(name = "socialAim")
    val swVarSocialAim: String,
    @Json(name = "socialAimName")
    val swVarSocialAimName: String,
    @Json(name = "select")
    var swVarSelect: Boolean = false
): Parcelable {
    override fun toString(): String {
        return swVarSocialAimName
    }
}
