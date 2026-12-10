package com.shallwe.net.ext

annotation class SwSignInType {
    companion object {
        const val MOBILE = "Mobile"
        const val GOOGLE = "Google"
        const val EMAIL = "Email"
    }
}

annotation class SwVersionType {
    companion object {
        const val FORCE = "Force"
        const val RECOMMEND = "Recommend"
        const val NONE = "None"
    }
}

annotation class SwGenderType {
    companion object {
        const val MALE = "Male"
        const val FEMALE = "Female"
        const val OTHER = "Other"
    }
}

annotation class SwVipType {
    companion object {
        const val NONE = "None"
        const val NORMAL = "Normal"
        const val YEAR = "Year"
    }
}

annotation class SwAuditStatus {
    companion object {
        const val WAIT = "Wait"
        const val PASS = "Pass"
        const val REFUSE = "Refuse"
    }
}

annotation class SwMediaType {
    companion object {
        const val PHOTO = "Photo"
        const val VIDEO = "Video"
    }
}

annotation class SwMsgType {
    companion object {
        const val TEXT = "Text"
        const val P = "Pic"
        const val V = "Video"
        const val PP = "PPic"
        const val PV = "PVideo"
        const val P_PICS = "PPics"
        const val P_VIDEOS = "PVideos"
        const val GIFT = "Gift"
    }
}

annotation class SwRechargeType {
    companion object {
        const val VIP = "Vip"
        const val WLM = "Wlm"
        const val FLC = "FlashChat"
        const val PP = "PrivatePhoto"
        const val PV = "PrivateVideo"
        const val CHAT = "Chat"
    }
}

fun String?.isTrue(): Boolean = this == "True"

fun Any?.safe2Long(): Long {
    return try {
        when (this) {
            is String -> toLong()
            is Int -> toLong()
            is Long -> this
            is Double -> toLong()
            else -> 0L
        }
    } catch (_: Exception) {
        0L
    }
}

