package com.shallwe.net.ext

import com.shallwe.host.SwHostConfig

fun String?.swFuncToImageUrl(): String {
    val value = this?.trim().orEmpty()
    if (value.isEmpty()) return ""
    if (value.startsWith("http") || value.startsWith("content:") || value.startsWith("file:")) return value
    if (value.startsWith("/storage") || value.startsWith("/data") || value.startsWith("/sdcard") || value.startsWith("/mnt")) return value
    return "${SwHostConfig.swVarImageUrl.trimEnd('/')}/$value"
}
