package com.whispr.net

open class SwNetException : RuntimeException {
    var swVarCode: Int? = 0

    constructor(message: String?) : super(message)
    constructor(code: Int?, message: String?) : super(message) {
        this.swVarCode = code
    }
}

sealed class SwNetState<T> {
    data class SwSuccess<T>(val swVarData: T) : SwNetState<T>()
    data class SwFailure<T>(val swVarError: SwNetException) : SwNetState<T>()
}

object SwNetCode {
    const val SUCCESS = 200
    const val TOKEN_INCORRECT = 500
    const val ERROR_TIPS = 501
    const val INSUFFICIENT_BALANCE = 1001
    const val WLM_LIMIT = 1002
    const val FLASHCHAT_LIMIT = 1003
    const val PRIVATE_PHOTO_LIMIT = 1004
    const val PRIVATE_VIDEO_LIMIT = 1005
    const val GIFT_LIMIT = 1009
    const val LOGIN_PASSWORD_ERROR = 1103
    const val LOGIN_INTERCEPT = 1104
    const val LOGIN_INTERCEPT_VPN = 9999
    const val LOGIN_INTERCEPT_CODE_START = 1120
    const val LOGIN_INTERCEPT_CODE_END = 1149
    const val USER_NICKNAME_INTERCEPT = 1105
    const val USER_SIGN_INTERCEPT = 1106
    const val TEXT_MSG_INTERCEPT = 1107
    const val PHOTO_MSG_INTERCEPT = 1108
    const val VIDEO_MSG_INTERCEPT = 1109
    const val USER_AVATAR_INTERCEPT = 1013
    const val UNLOCK_PUBLIC_FAILED = 1030
    const val CARD_POOL = 1016
}
