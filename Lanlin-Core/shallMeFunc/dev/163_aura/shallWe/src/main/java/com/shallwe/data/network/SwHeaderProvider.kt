package com.shallwe.data.network

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.os.Build
import android.provider.Settings
import android.telephony.TelephonyManager
import com.shallwe.data.db.SwSessionStore
import com.shallwe.host.SwHostConfig

import dev.zacsweers.metro.AppScope
import dev.zacsweers.metro.Inject
import dev.zacsweers.metro.SingleIn

@SingleIn(AppScope::class)
@Inject
class SwHeaderProvider(
    private val swVarContext: Context,
    private val swVarSessionStore: SwSessionStore,
) {
    fun swFuncHeaderInfo(): String {
        val version = swVarContext.packageManager.getPackageInfo(swVarContext.packageName, 0)
        val versionName = SwHostConfig.swVarVersionName ?: version.versionName ?: "1.0.0"
        val versionCode = SwHostConfig.swVarVersionCode?.toLong() ?: if (Build.VERSION.SDK_INT >= 28) {
            version.longVersionCode
        } else {
            @Suppress("DEPRECATION")
            version.versionCode.toLong()
        }
        val fields = linkedMapOf(
            "S" to swVarSessionStore.swFuncToken(),
            "K" to "",
            "L" to "EN",
            "T" to "A",
            "V" to "$versionName.$versionCode",
            "D" to Build.BRAND,
            "M" to Build.MODEL,
            "N" to swFuncNetworkType(),
            "R" to swFuncOperatorName(),
            "O" to "${Build.BRAND}_${Build.MODEL}_${Build.VERSION.RELEASE}",
            "X" to "",
            "I" to (SwHostConfig.swVarDeviceId ?: swVarSessionStore.swFuncDeviceId()),
            "W" to "",
            "AID" to swFuncAndroidId(),
            "H" to System.currentTimeMillis().toString(),
            "C" to "",
            "E" to "",
            "F" to "",
            "A" to "",
            "U" to "",
            "P" to SwHostConfig.swVarProductName,
        )
        return fields.entries.joinToString("&") { (key, value) -> "$key=$value" }
    }

    private fun swFuncAndroidId(): String {
        return Settings.Secure.getString(swVarContext.contentResolver, Settings.Secure.ANDROID_ID).orEmpty()
    }

    private fun swFuncOperatorName(): String {
        return try {
            val telephony = swVarContext.getSystemService(Context.TELEPHONY_SERVICE) as TelephonyManager
            telephony.networkOperatorName.orEmpty()
        } catch (_: Exception) {
            ""
        }
    }

    private fun swFuncNetworkType(): String {
        val manager = swVarContext.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val capabilities = manager.getNetworkCapabilities(manager.activeNetwork) ?: return ""
        return when {
            capabilities.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) -> "WIFI"
            capabilities.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) -> "MOBILE"
            else -> "OTHER"
        }
    }
}
