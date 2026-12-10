package com.shallwe.data.network

import android.content.Context
import android.content.Intent
import android.os.Process
import com.shallwe.host.SwHostConfig
import com.shallwe.module.BuildConfig

object SwEnv {
    const val INNER_182 = "182"
    const val INNER_183 = "183"
    const val TEST = "TEST"
    const val PRODUCT = "PRODUCT"

    fun swFuncServiceType(context: Context): String {
        val saved = swFuncPrefs(context).getString(PREF_KEY, "").orEmpty()
        if (saved.isBlank()) {
            swFuncSave(context, TEST)
            return TEST
        }
        return saved
    }

    fun swFuncBaseUrl(context: Context): String {
        SwHostConfig.swVarServerUrl?.let { return it }
        val raw = when (swFuncServiceType(context)) {
            INNER_182 -> BuildConfig.SERVER_URL_182
            INNER_183 -> BuildConfig.SERVER_URL_183
            PRODUCT -> BuildConfig.SERVER_URL
            else -> BuildConfig.SERVER_URL_TEST
        }
        return if (raw.endsWith("/")) raw else "$raw/"
    }

    fun swFuncImAppKey(context: Context): String {
        SwHostConfig.swVarImKey?.let { return it }
        val cipher = SwHostConfig.swVarImKeyCipher ?: when (swFuncServiceType(context)) {
            INNER_182, INNER_183 -> BuildConfig.IM_KEY_INNER
            PRODUCT -> BuildConfig.IM_KEY
            else -> BuildConfig.IM_KEY_TEST
        }
        return SwNetCrypto.swFuncDecrypt(cipher, IM_SECRET)
    }

    fun swFuncImUsesBeijing(context: Context): Boolean {
        SwHostConfig.swVarImUsesBeijing?.let { return it }
        val type = swFuncServiceType(context)
        return type == INNER_182 || type == INNER_183
    }

    fun swFuncSave(context: Context, serviceType: String) {
        swFuncPrefs(context).edit().putString(PREF_KEY, serviceType).apply()
    }

    fun swFuncRelaunch(context: Context) {
        val intent = context.packageManager.getLaunchIntentForPackage(context.packageName)?.apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK)
        }
        context.startActivity(intent)
        Process.killProcess(Process.myPid())
    }

    private fun swFuncPrefs(context: Context) = context.getSharedPreferences(PREF_NAME, Context.MODE_PRIVATE)

    private const val PREF_NAME = "shallwe_env"
    private const val PREF_KEY = "serviceType"
    private const val IM_SECRET = "com.shall.we"
}
