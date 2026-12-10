package com.shallwe.net.model

import com.squareup.moshi.Json
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
data class SwSignInBean(
    @Json(name = "uid")
    val swVarUid: String?,
    @Json(name = "userId")
    val swVarUserId: Long?,
    @Json(name = "regComplete")
    val swVarRegComplete: String?,
    @Json(name = "firstLogin")
    val swVarFirstLogin: String?,
    @Json(name = "nickname")
    val swVarNickname: String?,
    @Json(name = "headPic")
    val swVarHeadPic: String?,
    @Json(name = "age")
    val swVarAge: Int?,
    @Json(name = "sex")
    val swVarSex: String?,
    @Json(name = "birthDate")
    val swVarBirthDate: String?,
    @Json(name = "imToken")
    val swVarImToken: String?,
    @Json(name = "sessionId")
    val swVarSessionId: String?,
    @Json(name = "loginType")
    val swVarLoginType: String?,
    @Json(name = "userType")
    val swVarUserType: String?,// Register, Review
    @Json(name = "defaultNickname")
    val swVarDefaultNickname: String?,
    @Json(name = "backgroundPics")
    val swVarBackgroundPics: List<String>?,
    @Json(name = "organic")
    val swVarOrganic: String? = "",
): Parcelable
