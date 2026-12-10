package com.shallwe.net.model
import com.google.gson.annotations.SerializedName

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
@JsonClass(generateAdapter = true)
data class SwReportBean(
    @SerializedName("reportType")
    @Json(name = "reportType")
    val swVarReportType: String,
    @SerializedName("reportTypeName")
    @Json(name = "reportTypeName")
    val swVarReportTypeName: String,
    @SerializedName("isSelect")
    @Json(name = "isSelect")
    var swVarIsSelect: Boolean = false
): Parcelable
