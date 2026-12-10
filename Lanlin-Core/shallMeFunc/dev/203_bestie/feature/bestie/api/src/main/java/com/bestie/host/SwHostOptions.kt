package com.bestie.host

/**
 * Host overrides. Blank fields keep the standalone Bestie defaults.
 * Call [HostEmbed.Init] before any network or IM use.
 */
data class SwHostOptions(
    /** API origin, with or without a trailing slash. */
    val swVarServerUrl: String? = null,
    /** AES cipher of the Rong app key. The decrypt material stays the reference application id. */
    val swVarImKeyCipher: String? = null,
    /** Rong area. Null follows the server: 182/183 use Beijing, everything else uses North America. */
    val swVarImUsesBeijing: Boolean? = null,
    /** CDN origin for relative image keys. */
    val swVarImageUrl: String? = null,
    /** Name shown in the product UI. */
    val swVarDisplayName: String? = null,
    /** Network header `P`. Independent from [displayName]. */
    val swVarProductName: String? = null,
    val swVarTermsUrl: String? = null,
    val swVarPrivacyUrl: String? = null,
    val swVarCustomerEmail: String? = null,
    val swVarVersionName: String? = null,
    val swVarVersionCode: Int? = null,
    /** Network header `I` when the host already has a device id. */
    val swVarDeviceId: String? = null,
    /**
     * The host process already called Rong `connect`. This library registers its message type and
     * listens, and does not call `init` or `connect` again.
     */
    val swVarSyncImWhenHostConnected: Boolean = false,
)
