package com.shallwe.net.model

import com.squareup.moshi.Json
import android.os.Parcelable
import kotlinx.parcelize.Parcelize


@Parcelize
data class SwBannerModel(
    @Json(name = "bannerId")
    val swVarBannerId: String?,
    @Json(name = "pic")
    val swVarPic: String?,
    @Json(name = "showType")
    val swVarShowType: String?,
    @Json(name = "showValue")
    val swVarShowValue: String?,
    @Json(name = "title")
    val swVarTitle: String?,
): Parcelable

@Parcelize
data class SwPopupInfoModel(
    @Json(name = "nextReqTs")
    val swVarNextReqTs: Long,
    @Json(name = "popupConfigs")
    val swVarPopupConfigs: List<SwBannerModel>,
): Parcelable