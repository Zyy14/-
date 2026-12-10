package com.shallwe.net.model

import com.squareup.moshi.Json
data class SwRechargePrivilegeBean(
    @Json(name = "privilegeList")
    val swVarPrivilegeList: List<SwRechargePrivilegeItemBean>?
)

data class SwRechargePrivilegeItemBean(
    @Json(name = "type")
    val swVarType: String?,
    @Json(name = "title")
    val swVarTitle: String?,
    @Json(name = "remark")
    val swVarRemark: String?,
)

data class SwRechargeStatusModel(
    @Json(name = "bizId")
    val swVarBizId: String?,
    @Json(name = "status")
    val swVarStatus: String?, // Wait, Success, Refund, Retry
    @Json(name = "reason")
    val swVarReason: String?,
    @Json(name = "privilegeList")
    val swVarPrivilegeList: List<SwRechargePrivilegeItemBean>?
)