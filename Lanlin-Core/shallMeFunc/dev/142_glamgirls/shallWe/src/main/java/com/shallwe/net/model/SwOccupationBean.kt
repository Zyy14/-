package com.shallwe.net.model
import com.google.gson.annotations.SerializedName

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
@JsonClass(generateAdapter = true)
data class SwOccupationBean(
    @SerializedName("profession")
    @Json(name = "profession")
    val swVarProfession: String,
    @SerializedName("professionName")
    @Json(name = "professionName")
    val swVarProfessionName: String
): Parcelable {
    override fun toString(): String {
        return swVarProfessionName
    }
}
