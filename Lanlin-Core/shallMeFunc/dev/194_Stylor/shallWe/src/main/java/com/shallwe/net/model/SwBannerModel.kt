package com.shallwe.net.model
import com.google.gson.annotations.SerializedName

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass
import android.os.Parcelable
import kotlinx.parcelize.Parcelize


@Parcelize
@JsonClass(generateAdapter = true)
data class SwBannerModel(
    @SerializedName("bannerId")
    @Json(name = "bannerId")
    val swVarBannerId: String?,
    @SerializedName("pic")
    @Json(name = "pic")
    val swVarPic: String?,
    @SerializedName("showType")
    @Json(name = "showType")
    val swVarShowType: String?,
    @SerializedName("showValue")
    @Json(name = "showValue")
    val swVarShowValue: String?,
    @SerializedName("title")
    @Json(name = "title")
    val swVarTitle: String?,
): Parcelable

@Parcelize
@JsonClass(generateAdapter = true)
data class SwPopupInfoModel(
    @SerializedName("nextReqTs")
    @Json(name = "nextReqTs")
    val swVarNextReqTs: Long,
    @SerializedName("popupConfigs")
    @Json(name = "popupConfigs")
    val swVarPopupConfigs: List<SwBannerModel>,
): Parcelable