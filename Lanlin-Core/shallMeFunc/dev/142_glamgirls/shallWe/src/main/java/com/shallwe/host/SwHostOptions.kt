package com.shallwe.host

/**
 * Host overrides. Blank fields keep the standalone ShallWe defaults.
 * Call [SwHostEmbed.swFuncInit] before any network or IM use.
 */
data class SwHostOptions(
    /** API origin, with or without a trailing slash. */
    val swVarServerUrl: String? = null,
    /** Already-decrypted Rong app key. When set, the cipher is not decrypted again. */
    val swVarImKey: String? = null,
    /** AES cipher of the Rong app key. The decrypt material stays `com.shall.we`. */
    val swVarImKeyCipher: String? = null,
    /** Rong area. Null follows the server: 182/183 use Beijing, everything else uses North America. */
    val swVarImUsesBeijing: Boolean? = null,
    /** CDN origin for relative image keys. */
    val swVarImageUrl: String? = null,
    /** Name shown in the product UI. */
    val swVarDisplayName: String? = null,
    /** Network header `P`. Independent from [swVarDisplayName]. */
    val swVarProductName: String? = null,
    val swVarTermsUrl: String? = null,
    val swVarPrivacyUrl: String? = null,
    val swVarCustomerEmail: String? = null,
    val swVarVersionName: String? = null,
    val swVarVersionCode: Int? = null,
    /** Network header `I` when the host already has a device id. */
    val swVarDeviceId: String? = null,
    /**
     * The host process already called Rong `connect`. ShallWe registers its message type and
     * listens, and does not call `init` or `connect` again.
     */
    val swVarSyncImWhenHostConnected: Boolean = false,
)
