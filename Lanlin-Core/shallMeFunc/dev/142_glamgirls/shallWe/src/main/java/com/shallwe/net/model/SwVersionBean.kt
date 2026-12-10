package com.shallwe.net.model
import com.google.gson.annotations.SerializedName

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass
import com.shallwe.net.ext.SwVersionType


@JsonClass(generateAdapter = true)
data class SwVersionBean(
    @SerializedName("version")
    @Json(name = "version")
    val swVarVersion: SwVersionInfoBean?,
    @SerializedName("backImage")
    @Json(name = "backImage")
    val swVarBackImage: String?,
    @SerializedName("reviewVersion")
    @Json(name = "reviewVersion")
    val swVarReviewVersion: String?,// 是否处于审核模式(可选项：True、False)
    @SerializedName("vpnSwitch")
    @Json(name = "vpnSwitch")
    val swVarVpnSwitch: String?,// 是否校验VPN开关(可选项：True、False)
    @SerializedName("payToAd")
    @Json(name = "payToAd")
    val swVarPayToAd: String?,//  是否上报Adjust(可选项：True、False)
    @SerializedName("threePay")
    @Json(name = "threePay")
    val swVarThreePay: String?,// (可选项：True、False)
    @SerializedName("ppvsEnable")
    @Json(name = "ppvsEnable")
    val swVarPpvsEnable: String?,// (可选项：True、False)
)

@JsonClass(generateAdapter = true)
data class SwVersionInfoBean(
    @SerializedName("updateType")
    @Json(name = "updateType")
    val swVarUpdateType: String?,// 版本升级类型，Force：强制更新，Recommend：推荐更新，None：无更新
    @SerializedName("newVersion")
    @Json(name = "newVersion")
    val swVarNewVersion: String?,// 新版本号
    @SerializedName("updateContent")
    @Json(name = "updateContent")
    val swVarUpdateContent: String?,
    @SerializedName("installUrl")
    @Json(name = "installUrl")
    val swVarInstallUrl: String?,// 下载地址
) {
    fun swFuncHasNewVersion(): Boolean {
        return swVarUpdateType == SwVersionType.RECOMMEND || swVarUpdateType == SwVersionType.FORCE
    }
}