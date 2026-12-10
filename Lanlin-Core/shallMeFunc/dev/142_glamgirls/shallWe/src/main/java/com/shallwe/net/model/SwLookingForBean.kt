package com.shallwe.net.model
import com.google.gson.annotations.SerializedName

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
@JsonClass(generateAdapter = true)
data class SwLookingForBean(
    @SerializedName("socialAim")
    @Json(name = "socialAim")
    val swVarSocialAim: String,
    @SerializedName("socialAimName")
    @Json(name = "socialAimName")
    val swVarSocialAimName: String,
    @SerializedName("select")
    @Json(name = "select")
    var swVarSelect: Boolean = false
): Parcelable {
    override fun toString(): String {
        return swVarSocialAimName
    }
}
