package com.shallwe.net.model

import com.squareup.moshi.Json
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
data class SwReportBean(
    @Json(name = "reportType")
    val swVarReportType: String,
    @Json(name = "reportTypeName")
    val swVarReportTypeName: String,
    @Json(name = "isSelect")
    var swVarIsSelect: Boolean = false
): Parcelable
