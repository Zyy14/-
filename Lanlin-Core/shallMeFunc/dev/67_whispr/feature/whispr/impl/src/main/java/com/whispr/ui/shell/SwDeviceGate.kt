package com.whispr.ui.shell

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.location.Geocoder
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.os.Bundle
import androidx.core.content.ContextCompat
import com.whispr.impl.BuildConfig
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withTimeoutOrNull
import kotlin.coroutines.resume

internal data class SwPlaceFix(
    val lat: String,
    val lng: String,
    val country: String,
    val state: String,
    val city: String,
    val granted: Int,
)

internal fun locationGranted(context: Context): Boolean {
    val fine = ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED
    val coarse = ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED
    return fine || coarse
}

internal fun locationEnabled(context: Context): Boolean {
    val manager = context.getSystemService(LocationManager::class.java) ?: return false
    return manager.isProviderEnabled(LocationManager.GPS_PROVIDER) || manager.isProviderEnabled(LocationManager.NETWORK_PROVIDER)
}

internal fun notificationsOn(context: Context): Boolean {
    return androidx.core.app.NotificationManagerCompat.from(context).areNotificationsEnabled()
}

internal suspend fun captureLocation(context: Context): SwPlaceFix {
    if (!locationGranted(context)) return SwPlaceFix("", "", "", "", "", 0)
    if (BuildConfig.DEBUG) return SwPlaceFix("34.138082", "-118.353338", "United States", "California", "Los Angeles", 1)
    val manager = context.getSystemService(LocationManager::class.java)
        ?: return SwPlaceFix("", "", "", "", "", 1)
    val last = runCatching { manager.getLastKnownLocation(LocationManager.GPS_PROVIDER) }.getOrNull()
        ?: runCatching { manager.getLastKnownLocation(LocationManager.NETWORK_PROVIDER) }.getOrNull()
    val point = last ?: withTimeoutOrNull(4_000) { requestOnce(manager) }
        ?: return SwPlaceFix("", "", "", "", "", 1)
    val place = runCatching { Geocoder(context).getFromLocation(point.latitude, point.longitude, 1)?.firstOrNull() }.getOrNull()
    return SwPlaceFix(
        point.latitude.toString(),
        point.longitude.toString(),
        place?.countryName.orEmpty(),
        place?.adminArea.orEmpty(),
        place?.locality.orEmpty(),
        1,
    )
}

private suspend fun requestOnce(manager: LocationManager): Location? = suspendCancellableCoroutine { cont ->
    val provider = when {
        manager.isProviderEnabled(LocationManager.GPS_PROVIDER) -> LocationManager.GPS_PROVIDER
        manager.isProviderEnabled(LocationManager.NETWORK_PROVIDER) -> LocationManager.NETWORK_PROVIDER
        else -> {
            cont.resume(null)
            return@suspendCancellableCoroutine
        }
    }
    val listener = object : LocationListener {
        override fun onLocationChanged(location: Location) {
            manager.removeUpdates(this)
            if (cont.isActive) cont.resume(location)
        }
        @Deprecated("Deprecated in Java")
        override fun onStatusChanged(provider: String?, status: Int, extras: Bundle?) = Unit
        override fun onProviderEnabled(provider: String) = Unit
        override fun onProviderDisabled(provider: String) = Unit
    }
    runCatching { manager.requestLocationUpdates(provider, 0L, 0f, listener) }
    cont.invokeOnCancellation { runCatching { manager.removeUpdates(listener) } }
}
