package com.shallwe.host

object SwHostConfig {
    const val swVarDefaultImageUrl = "https://cdn.shallwe-app.com"
    const val swVarDefaultDisplayName = "ShallWe"
    const val swVarDefaultProductName = "ShallWe"
    const val swVarDefaultTermsUrl =
        "https://docs.google.com/document/d/1s9w8kg6W2LrUdj3cmn5wtGcfd1qt7991sO2CAPz-89o/edit?usp=sharing"
    const val swVarDefaultPrivacyUrl =
        "https://docs.google.com/document/d/15YFN9iTw-wjKgGhvcRkqKlQRTX05YXkk07EYq7rQoEg/edit?usp=sharing"
    const val swVarDefaultCustomerEmail = "service@shallwe-app.com"

    @Volatile
    var swVarAttached: Boolean = false

    @Volatile
    var swVarServerUrl: String? = null

    @Volatile
    var swVarImKeyCipher: String? = null

    @Volatile
    var swVarImUsesBeijing: Boolean? = null

    @Volatile
    var swVarImageUrl: String = swVarDefaultImageUrl

    @Volatile
    var swVarDisplayName: String = swVarDefaultDisplayName

    @Volatile
    var swVarProductName: String = swVarDefaultProductName

    @Volatile
    var swVarTermsUrl: String = swVarDefaultTermsUrl

    @Volatile
    var swVarPrivacyUrl: String = swVarDefaultPrivacyUrl

    @Volatile
    var swVarCustomerEmail: String = swVarDefaultCustomerEmail

    @Volatile
    var swVarVersionName: String? = null

    @Volatile
    var swVarVersionCode: Int? = null

    @Volatile
    var swVarDeviceId: String? = null

    @Volatile
    var swVarSyncImWhenHostConnected: Boolean = false

    fun swFuncApply(options: SwHostOptions?) {
        val opts = options ?: SwHostOptions()
        swVarAttached = options != null
        swVarServerUrl = opts.swVarServerUrl?.trim()?.trimEnd('/')?.takeIf { it.isNotEmpty() }?.let { "$it/" }
        swVarImKeyCipher = opts.swVarImKeyCipher?.trim()?.takeIf { it.isNotEmpty() }
        swVarImUsesBeijing = opts.swVarImUsesBeijing
        swVarImageUrl = opts.swVarImageUrl?.trim()?.trimEnd('/')?.takeIf { it.isNotEmpty() } ?: swVarDefaultImageUrl
        swVarDisplayName = opts.swVarDisplayName?.trim()?.takeIf { it.isNotEmpty() } ?: swVarDefaultDisplayName
        swVarProductName = opts.swVarProductName?.trim()?.takeIf { it.isNotEmpty() } ?: swVarDefaultProductName
        swVarTermsUrl = opts.swVarTermsUrl?.trim()?.takeIf { it.isNotEmpty() } ?: swVarDefaultTermsUrl
        swVarPrivacyUrl = opts.swVarPrivacyUrl?.trim()?.takeIf { it.isNotEmpty() } ?: swVarDefaultPrivacyUrl
        swVarCustomerEmail = opts.swVarCustomerEmail?.trim()?.takeIf { it.isNotEmpty() } ?: swVarDefaultCustomerEmail
        swVarVersionName = opts.swVarVersionName?.trim()?.takeIf { it.isNotEmpty() }
        swVarVersionCode = opts.swVarVersionCode
        swVarDeviceId = opts.swVarDeviceId?.trim()?.takeIf { it.isNotEmpty() }
        swVarSyncImWhenHostConnected = opts.swVarSyncImWhenHostConnected
    }
}
