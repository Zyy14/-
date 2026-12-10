package com.shallwe.net.model
import com.google.gson.annotations.SerializedName

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass
@JsonClass(generateAdapter = true)
data class SwRechargePrivilegeBean(
    @SerializedName("privilegeList")
    @Json(name = "privilegeList")
    val swVarPrivilegeList: List<SwRechargePrivilegeItemBean>?
)

@JsonClass(generateAdapter = true)
data class SwRechargePrivilegeItemBean(
    @SerializedName("type")
    @Json(name = "type")
    val swVarType: String?,
    @SerializedName("title")
    @Json(name = "title")
    val swVarTitle: String?,
    @SerializedName("remark")
    @Json(name = "remark")
    val swVarRemark: String?,
)

@JsonClass(generateAdapter = true)
data class SwRechargeStatusModel(
    @SerializedName("bizId")
    @Json(name = "bizId")
    val swVarBizId: String?,
    @SerializedName("status")
    @Json(name = "status")
    val swVarStatus: String?, // Wait, Success, Refund, Retry
    @SerializedName("reason")
    @Json(name = "reason")
    val swVarReason: String?,
    @SerializedName("privilegeList")
    @Json(name = "privilegeList")
    val swVarPrivilegeList: List<SwRechargePrivilegeItemBean>?
)