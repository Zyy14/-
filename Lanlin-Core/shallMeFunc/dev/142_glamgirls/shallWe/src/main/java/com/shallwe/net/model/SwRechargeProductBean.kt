package com.shallwe.net.model
import com.google.gson.annotations.SerializedName

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
@JsonClass(generateAdapter = true)
data class SwRechargeProductBean(
    @SerializedName("payTypes")
    @Json(name = "payTypes")
    val swVarPayTypes: String?,
    @SerializedName("privilegeList")
    @Json(name = "privilegeList")
    val swVarPrivilegeList: List<SwProductBean>? = listOf(),
    @SerializedName("privilegeList2")
    @Json(name = "privilegeList2")
    val swVarPrivilegeList2: List<SwProductBean>? = listOf(),
    @SerializedName("tplList")
    @Json(name = "tplList")
    val swVarTplList: List<SwProductTplBean>? = listOf(),
    @SerializedName("subscribeNums")
    @Json(name = "subscribeNums")
    val swVarSubscribeNums: String?,
    @SerializedName("vipType")
    @Json(name = "vipType")
    val swVarVipType: String?,
    @SerializedName("subscription")
    @Json(name = "subscription")
    val swVarSubscription: String?,
    @SerializedName("unpaidPics")
    @Json(name = "unpaidPics")
    val swVarUnpaidPics: List<String>? = listOf(),
    @SerializedName("unpaidVideos")
    @Json(name = "unpaidVideos")
    val swVarUnpaidVideos: List<String>? = listOf(),
    @SerializedName("threePayChannelList")
    @Json(name = "threePayChannelList")
    var swVarThreePayChannelList: List<SwPaymentChannelBean>? = listOf(),
): Parcelable

@Parcelize
@JsonClass(generateAdapter = true)
data class SwPaymentChannelBean(
    @SerializedName("channelId")
    @Json(name = "channelId")
    val swVarChannelId: String? = "",
    @SerializedName("channelCode")
    @Json(name = "channelCode")
    val swVarChannelCode: String? = "",
    @SerializedName("channelName")
    @Json(name = "channelName")
    val swVarChannelName: String? = "",
    @SerializedName("channelLogo")
    @Json(name = "channelLogo")
    val swVarChannelLogo: String? = "",
    @SerializedName("channelURL")
    @Json(name = "channelURL")
    val swVarChannelURL: String? = "",
    @SerializedName("channelCharge")
    @Json(name = "channelCharge")
    val swVarChannelCharge: String? = "",
    @SerializedName("orderNum")
    @Json(name = "orderNum")
    val swVarOrderNum: Int? = 50,
    @SerializedName("discountDTOList")
    @Json(name = "discountDTOList")
    val swVarDiscountDTOList: List<SwChannelBean>? = listOf(),
    @SerializedName("index")
    @Json(name = "index")
    var swVarIndex: Int? = 0,
    @SerializedName("isSelect")
    @Json(name = "isSelect")
    var swVarIsSelect: Boolean? = false
): Parcelable

@Parcelize
@JsonClass(generateAdapter = true)
data class SwChannelBean(
    @SerializedName("tplId")
    @Json(name = "tplId")
    val swVarTplId: String? = "",
    @SerializedName("oriPrice")
    @Json(name = "oriPrice")
    val swVarOriPrice: String? = "",//原始价格
    @SerializedName("oriPriceStr")
    @Json(name = "oriPriceStr")
    val swVarOriPriceStr: String? = "",
    @SerializedName("oriCount")
    @Json(name = "oriCount")
    var swVarOriCount: String? = "",//原始数量
    @SerializedName("privilegeType")
    @Json(name = "privilegeType")
    var swVarPrivilegeType: Int? = -1,// 优惠方式 1:低价格同商品 2:同价格多商品
    @SerializedName("payPrice")
    @Json(name = "payPrice")
    var swVarPayPrice: String? = "",//优惠价格
    @SerializedName("payPriceStr")
    @Json(name = "payPriceStr")
    var swVarPayPriceStr: String? = "",
    @SerializedName("payCount")
    @Json(name = "payCount")
    var swVarPayCount: String? = "",//优惠数量
    @SerializedName("savePrice")
    @Json(name = "savePrice")
    var swVarSavePrice: String? = "",//节省金额
    @SerializedName("savePriceStr")
    @Json(name = "savePriceStr")
    var swVarSavePriceStr: String? = "",
    @SerializedName("saveCount")
    @Json(name = "saveCount")
    var swVarSaveCount: String? = "",//赠送数量
    @SerializedName("page")
    @Json(name = "page")
    var swVarPage: String? = "",
    @SerializedName("tplType")
    @Json(name = "tplType")
    var swVarTplType: String? = "",
    @SerializedName("tplName")
    @Json(name = "tplName")
    var swVarTplName: String? = "",
    @SerializedName("channelCharge")
    @Json(name = "channelCharge")
    var swVarChannelCharge: String? = "",
    @SerializedName("productId")
    @Json(name = "productId")
    var swVarProductId: String? = "",
    @SerializedName("payFrom")
    @Json(name = "payFrom")
    var swVarPayFrom: String? = "",
): Parcelable

@Parcelize
@JsonClass(generateAdapter = true)
data class SwProductBean(
    @SerializedName("type")
    @Json(name = "type")
    val swVarType: String?,
    @SerializedName("title")
    @Json(name = "title")
    val swVarTitle: String?,
    @SerializedName("remark")
    @Json(name = "remark")
    var swVarRemark: String?,
    @SerializedName("remarkList")
    @Json(name = "remarkList")
    val swVarRemarkList: List<String>? = listOf()
): Parcelable

@Parcelize
@JsonClass(generateAdapter = true)
data class SwProductTplBean(
    @SerializedName("tplId")
    @Json(name = "tplId")
    val swVarTplId: String,
    @SerializedName("tplType")
    @Json(name = "tplType")
    var swVarTplType: String?,
    @SerializedName("tplName")
    @Json(name = "tplName")
    val swVarTplName: String?,
    @SerializedName("productId")
    @Json(name = "productId")
    val swVarProductId: String,
    @SerializedName("count")
    @Json(name = "count")
    val swVarCount: String?,
    @SerializedName("money")
    @Json(name = "money")
    val swVarMoney: String?,
    @SerializedName("dayMoney")
    @Json(name = "dayMoney")
    val swVarDayMoney: String?,
    @SerializedName("discountInfo")
    @Json(name = "discountInfo")
    val swVarDiscountInfo: String?,
    @SerializedName("defaultTpl")
    @Json(name = "defaultTpl")
    val swVarDefaultTpl: String?,
    @SerializedName("ttl")
    @Json(name = "ttl")
    var swVarTtl: Int? = -1,
    @SerializedName("googleMoney")
    @Json(name = "googleMoney")
    var swVarGoogleMoney: String? = null,
    @SerializedName("googlePrice")
    @Json(name = "googlePrice")
    var swVarGooglePrice: String? = null,
    @SerializedName("googlePriceUnit")
    @Json(name = "googlePriceUnit")
    var swVarGooglePriceUnit: String? = null,
    @SerializedName("isSelect")
    @Json(name = "isSelect")
    var swVarIsSelect: Boolean = false,
    @SerializedName("page")
    @Json(name = "page")
    var swVarPage: String? = ""
): Parcelable


@Parcelize
@JsonClass(generateAdapter = true)
data class SwLimitPremiumModel(
    @SerializedName("ttl")
    @Json(name = "ttl")
    val swVarTtl: Int?,
    @SerializedName("oriPrice")
    @Json(name = "oriPrice")
    val swVarOriPrice: Double?,
    @SerializedName("prePrice")
    @Json(name = "prePrice")
    val swVarPrePrice: Double?,
    @SerializedName("dayUnit")
    @Json(name = "dayUnit")
    val swVarDayUnit: Double?,
    @SerializedName("discount")
    @Json(name = "discount")
    val swVarDiscount: String?,
    @SerializedName("count")
    @Json(name = "count")
    val swVarCount: String?,
    @SerializedName("tplId")
    @Json(name = "tplId")
    val swVarTplId: String?,
    @SerializedName("tplName")
    @Json(name = "tplName")
    val swVarTplName: String?,
    @SerializedName("productId")
    @Json(name = "productId")
    val swVarProductId: String?,
    @SerializedName("subscription")
    @Json(name = "subscription")
    val swVarSubscription: String?,
    @SerializedName("googleMoney")
    @Json(name = "googleMoney")
    var swVarGoogleMoney: String? = null,
    @SerializedName("googlePrice")
    @Json(name = "googlePrice")
    var swVarGooglePrice: String? = null,
    @SerializedName("googlePriceUnit")
    @Json(name = "googlePriceUnit")
    var swVarGooglePriceUnit: String? = null,
): Parcelable