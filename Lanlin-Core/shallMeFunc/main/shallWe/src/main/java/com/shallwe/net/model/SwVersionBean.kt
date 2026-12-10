package com.shallwe.net.model

import com.squareup.moshi.Json
import com.shallwe.net.ext.SwVersionType


data class SwVersionBean(
    @Json(name = "version")
    val swVarVersion: SwVersionInfoBean?,
    @Json(name = "backImage")
    val swVarBackImage: String?,
    @Json(name = "reviewVersion")
    val swVarReviewVersion: String?,// 是否处于审核模式(可选项：True、False)
    @Json(name = "vpnSwitch")
    val swVarVpnSwitch: String?,// 是否校验VPN开关(可选项：True、False)
    @Json(name = "payToAd")
    val swVarPayToAd: String?,//  是否上报Adjust(可选项：True、False)
    @Json(name = "threePay")
    val swVarThreePay: String?,// (可选项：True、False)
    @Json(name = "ppvsEnable")
    val swVarPpvsEnable: String?,// (可选项：True、False)
)

data class SwVersionInfoBean(
    @Json(name = "updateType")
    val swVarUpdateType: String?,// 版本升级类型，Force：强制更新，Recommend：推荐更新，None：无更新
    @Json(name = "newVersion")
    val swVarNewVersion: String?,// 新版本号
    @Json(name = "updateContent")
    val swVarUpdateContent: String?,
    @Json(name = "installUrl")
    val swVarInstallUrl: String?,// 下载地址
) {
    fun swFuncHasNewVersion(): Boolean {
        return swVarUpdateType == SwVersionType.RECOMMEND || swVarUpdateType == SwVersionType.FORCE
    }
}