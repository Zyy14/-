package com.shallwe.net.model
import com.google.gson.annotations.SerializedName

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
@JsonClass(generateAdapter = true)
data class SwSignInBean(
    @SerializedName("uid")
    @Json(name = "uid")
    val swVarUid: String?,
    @SerializedName("userId")
    @Json(name = "userId")
    val swVarUserId: Long?,
    @SerializedName("regComplete")
    @Json(name = "regComplete")
    val swVarRegComplete: String?,
    @SerializedName("firstLogin")
    @Json(name = "firstLogin")
    val swVarFirstLogin: String?,
    @SerializedName("nickname")
    @Json(name = "nickname")
    val swVarNickname: String?,
    @SerializedName("headPic")
    @Json(name = "headPic")
    val swVarHeadPic: String?,
    @SerializedName("age")
    @Json(name = "age")
    val swVarAge: Int?,
    @SerializedName("sex")
    @Json(name = "sex")
    val swVarSex: String?,
    @SerializedName("birthDate")
    @Json(name = "birthDate")
    val swVarBirthDate: String?,
    @SerializedName("imToken")
    @Json(name = "imToken")
    val swVarImToken: String?,
    @SerializedName("sessionId")
    @Json(name = "sessionId")
    val swVarSessionId: String?,
    @SerializedName("loginType")
    @Json(name = "loginType")
    val swVarLoginType: String?,
    @SerializedName("userType")
    @Json(name = "userType")
    val swVarUserType: String?,// Register, Review
    @SerializedName("defaultNickname")
    @Json(name = "defaultNickname")
    val swVarDefaultNickname: String?,
    @SerializedName("backgroundPics")
    @Json(name = "backgroundPics")
    val swVarBackgroundPics: List<String>?,
    @SerializedName("organic")
    @Json(name = "organic")
    val swVarOrganic: String? = "",
): Parcelable
