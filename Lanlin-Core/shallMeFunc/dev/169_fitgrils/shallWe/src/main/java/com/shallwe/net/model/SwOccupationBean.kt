package com.shallwe.net.model

import com.squareup.moshi.Json
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
data class SwOccupationBean(
    @Json(name = "profession")
    val swVarProfession: String,
    @Json(name = "professionName")
    val swVarProfessionName: String
): Parcelable {
    override fun toString(): String {
        return swVarProfessionName
    }
}
