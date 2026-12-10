package com.shallwe.net.model

import com.squareup.moshi.Json
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
data class SwRechargeProductBean(
    @Json(name = "payTypes")
    val swVarPayTypes: String?,
    @Json(name = "privilegeList")
    val swVarPrivilegeList: List<SwProductBean>? = listOf(),
    @Json(name = "privilegeList2")
    val swVarPrivilegeList2: List<SwProductBean>? = listOf(),
    @Json(name = "tplList")
    val swVarTplList: List<SwProductTplBean>? = listOf(),
    @Json(name = "subscribeNums")
    val swVarSubscribeNums: String?,
    @Json(name = "vipType")
    val swVarVipType: String?,
    @Json(name = "subscription")
    val swVarSubscription: String?,
    @Json(name = "unpaidPics")
    val swVarUnpaidPics: List<String>? = listOf(),
    @Json(name = "unpaidVideos")
    val swVarUnpaidVideos: List<String>? = listOf(),
    @Json(name = "threePayChannelList")
    var swVarThreePayChannelList: List<SwPaymentChannelBean>? = listOf(),
): Parcelable

@Parcelize
data class SwPaymentChannelBean(
    @Json(name = "channelId")
    val swVarChannelId: String? = "",
    @Json(name = "channelCode")
    val swVarChannelCode: String? = "",
    @Json(name = "channelName")
    val swVarChannelName: String? = "",
    @Json(name = "channelLogo")
    val swVarChannelLogo: String? = "",
    @Json(name = "channelURL")
    val swVarChannelURL: String? = "",
    @Json(name = "channelCharge")
    val swVarChannelCharge: String? = "",
    @Json(name = "orderNum")
    val swVarOrderNum: Int? = 50,
    @Json(name = "discountDTOList")
    val swVarDiscountDTOList: List<SwChannelBean>? = listOf(),
    @Json(name = "index")
    var swVarIndex: Int? = 0,
    @Json(name = "isSelect")
    var swVarIsSelect: Boolean? = false
): Parcelable

@Parcelize
data class SwChannelBean(
    @Json(name = "tplId")
    val swVarTplId: String? = "",
    @Json(name = "oriPrice")
    val swVarOriPrice: String? = "",//原始价格
    @Json(name = "oriPriceStr")
    val swVarOriPriceStr: String? = "",
    @Json(name = "oriCount")
    var swVarOriCount: String? = "",//原始数量
    @Json(name = "privilegeType")
    var swVarPrivilegeType: Int? = -1,// 优惠方式 1:低价格同商品 2:同价格多商品
    @Json(name = "payPrice")
    var swVarPayPrice: String? = "",//优惠价格
    @Json(name = "payPriceStr")
    var swVarPayPriceStr: String? = "",
    @Json(name = "payCount")
    var swVarPayCount: String? = "",//优惠数量
    @Json(name = "savePrice")
    var swVarSavePrice: String? = "",//节省金额
    @Json(name = "savePriceStr")
    var swVarSavePriceStr: String? = "",
    @Json(name = "saveCount")
    var swVarSaveCount: String? = "",//赠送数量
    @Json(name = "page")
    var swVarPage: String? = "",
    @Json(name = "tplType")
    var swVarTplType: String? = "",
    @Json(name = "tplName")
    var swVarTplName: String? = "",
    @Json(name = "channelCharge")
    var swVarChannelCharge: String? = "",
    @Json(name = "productId")
    var swVarProductId: String? = "",
    @Json(name = "payFrom")
    var swVarPayFrom: String? = "",
): Parcelable

@Parcelize
data class SwProductBean(
    @Json(name = "type")
    val swVarType: String?,
    @Json(name = "title")
    val swVarTitle: String?,
    @Json(name = "remark")
    var swVarRemark: String?,
    @Json(name = "remarkList")
    val swVarRemarkList: List<String>? = listOf()
): Parcelable

@Parcelize
data class SwProductTplBean(
    @Json(name = "tplId")
    val swVarTplId: String,
    @Json(name = "tplType")
    var swVarTplType: String?,
    @Json(name = "tplName")
    val swVarTplName: String?,
    @Json(name = "productId")
    val swVarProductId: String,
    @Json(name = "count")
    val swVarCount: String?,
    @Json(name = "money")
    val swVarMoney: String?,
    @Json(name = "dayMoney")
    val swVarDayMoney: String?,
    @Json(name = "discountInfo")
    val swVarDiscountInfo: String?,
    @Json(name = "defaultTpl")
    val swVarDefaultTpl: String?,
    @Json(name = "ttl")
    var swVarTtl: Int? = -1,
    @Json(name = "googleMoney")
    var swVarGoogleMoney: String? = null,
    @Json(name = "googlePrice")
    var swVarGooglePrice: String? = null,
    @Json(name = "googlePriceUnit")
    var swVarGooglePriceUnit: String? = null,
    @Json(name = "isSelect")
    var swVarIsSelect: Boolean = false,
    @Json(name = "page")
    var swVarPage: String? = ""
): Parcelable


@Parcelize
data class SwLimitPremiumModel(
    @Json(name = "ttl")
    val swVarTtl: Int?,
    @Json(name = "oriPrice")
    val swVarOriPrice: Double?,
    @Json(name = "prePrice")
    val swVarPrePrice: Double?,
    @Json(name = "dayUnit")
    val swVarDayUnit: Double?,
    @Json(name = "discount")
    val swVarDiscount: String?,
    @Json(name = "count")
    val swVarCount: String?,
    @Json(name = "tplId")
    val swVarTplId: String?,
    @Json(name = "tplName")
    val swVarTplName: String?,
    @Json(name = "productId")
    val swVarProductId: String?,
    @Json(name = "subscription")
    val swVarSubscription: String?,
    @Json(name = "googleMoney")
    var swVarGoogleMoney: String? = null,
    @Json(name = "googlePrice")
    var swVarGooglePrice: String? = null,
    @Json(name = "googlePriceUnit")
    var swVarGooglePriceUnit: String? = null,
): Parcelable