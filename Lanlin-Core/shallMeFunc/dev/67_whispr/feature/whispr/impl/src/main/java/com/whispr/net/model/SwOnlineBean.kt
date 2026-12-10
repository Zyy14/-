package com.whispr.net.model

import com.squareup.moshi.JsonClass
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@JsonClass(generateAdapter = true)
@Parcelize
data class SwOnlineBean(val onlineId: String): Parcelable
