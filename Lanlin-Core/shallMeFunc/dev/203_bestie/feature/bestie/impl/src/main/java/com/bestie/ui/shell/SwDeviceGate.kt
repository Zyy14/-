package com.bestie.ui.shell

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.location.Geocoder
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.os.Build
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.ActivityResultLauncher
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.LocationOn
import androidx.compose.material.icons.outlined.Notifications
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.window.Dialog
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.bestie.domain.social.SwProfileUseCase
import com.bestie.impl.BuildConfig
import com.bestie.ui.chrome.swFuncGlyph
import com.bestie.ui.chrome.swFuncLabel
import com.bestie.ui.chrome.swFuncPrimaryButton
import com.bestie.ui.token.SwTokens
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.util.Locale
import kotlin.coroutines.resume

private var swVarLocationReported = false

@Composable
fun SwReportLocation(profile: SwProfileUseCase) {
    val context = LocalContext.current
    LaunchedEffect(Unit) {
        if (swVarLocationReported) return@LaunchedEffect
        swVarLocationReported = true
        swFuncPublishLocation(context, profile, context.swFuncLocationReady())
    }
}

@Composable
fun SwLocationEntry(profile: SwProfileUseCase) {
    val context = LocalContext.current
    val swVarScope = rememberCoroutineScope()
    var swVarReady by remember { mutableStateOf(context.swFuncLocationReady()) }
    var swVarAskService by remember { mutableStateOf(false) }
    var swVarAwaitSettings by remember { mutableStateOf(false) }
    val swVarLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { result ->
        val granted = result[Manifest.permission.ACCESS_FINE_LOCATION] == true &&
            result[Manifest.permission.ACCESS_COARSE_LOCATION] == true &&
            context.swFuncLocationServiceOn()
        swVarReady = granted
        swVarScope.launch { swFuncPublishLocation(context, profile, granted) }
    }
    val lifecycleOwner = LocalLifecycleOwner.current
    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event != Lifecycle.Event.ON_RESUME) return@LifecycleEventObserver
            swVarReady = context.swFuncLocationReady()
            if (swVarAwaitSettings) {
                swVarAwaitSettings = false
                swVarScope.launch { swFuncPublishLocation(context, profile, swVarReady) }
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
    }
    if (!swVarReady) {
        Row(
            Modifier
                .fillMaxWidth()
                .clickable {
                    if (!context.swFuncLocationServiceOn()) swVarAskService = true
                    else swVarLauncher.launch(arrayOf(Manifest.permission.ACCESS_COARSE_LOCATION, Manifest.permission.ACCESS_FINE_LOCATION))
                }
                .padding(SwTokens.spaceM),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(
                Modifier.size(SwTokens.iconLarge).clip(RoundedCornerShape(SwTokens.radiusS)).background(SwTokens.grayWarm),
                contentAlignment = Alignment.Center,
            ) {
                swFuncGlyph(Icons.Outlined.LocationOn, SwTokens.pinkGlow, "Location", Modifier.size(SwTokens.icon))
            }
            Column(Modifier.padding(start = SwTokens.spaceM).weight(1f)) {
                swFuncLabel("Location", SwTokens.bodyLarge.copy(color = SwTokens.white, fontWeight = FontWeight.W600))
                swFuncLabel("Enable location to discover people nearby", SwTokens.caption)
            }
        }
    }
    if (swVarAskService) {
        SwServicePrompt(
            onAction = {
                swVarAskService = false
                swVarAwaitSettings = true
                context.startActivity(Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            },
            onLater = {
                swVarAskService = false
                swVarScope.launch { swFuncPublishLocation(context, profile, false) }
            },
        )
    }
}

@Composable
fun SwNotifyEntry(profile: SwProfileUseCase) {
    val context = LocalContext.current
    val swVarScope = rememberCoroutineScope()
    var swVarEnabled by remember { mutableStateOf(context.swFuncNotificationsOn()) }
    var swVarAwaitSettings by remember { mutableStateOf(false) }
    var swVarReported by remember { mutableStateOf(false) }
    val swVarLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {
        swVarEnabled = context.swFuncNotificationsOn()
        swVarScope.launch { profile.swFuncReportNotify(swVarEnabled) }
    }
    val lifecycleOwner = LocalLifecycleOwner.current
    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event != Lifecycle.Event.ON_RESUME) return@LifecycleEventObserver
            swVarEnabled = context.swFuncNotificationsOn()
            if (swVarAwaitSettings) {
                swVarAwaitSettings = false
                swVarScope.launch { profile.swFuncReportNotify(swVarEnabled) }
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
    }
    LaunchedEffect(Unit) {
        if (swVarReported) return@LaunchedEffect
        swVarReported = true
        profile.swFuncReportNotify(context.swFuncNotificationsOn())
        swVarEnabled = context.swFuncNotificationsOn()
    }
    if (!swVarEnabled) {
        Row(
            Modifier
                .fillMaxWidth()
                .background(SwTokens.cream)
                .clickable { swFuncAskNotifications(context, swVarLauncher) { swVarAwaitSettings = true } }
                .padding(horizontal = SwTokens.spaceL, vertical = SwTokens.spaceM),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            swFuncGlyph(Icons.Outlined.Notifications, SwTokens.pinkGlow, "Notifications", Modifier.size(SwTokens.icon))
            Column(Modifier.padding(start = SwTokens.spaceM).weight(1f)) {
                swFuncLabel("Don't Miss Any Message", SwTokens.bodyLarge.copy(color = SwTokens.white, fontWeight = FontWeight.W600))
                swFuncLabel("Enable Notifications to Stay Updated with New Message. You Can Change this in Settings.", SwTokens.caption)
            }
        }
    }
}

@Composable
private fun SwServicePrompt(onAction: () -> Unit, onLater: () -> Unit) {
    Dialog(onDismissRequest = onLater) {
        Column(
            Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(SwTokens.radiusL))
                .background(SwTokens.cream)
                .padding(SwTokens.spaceL),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(SwTokens.spaceM),
        ) {
            swFuncLabel("Find Nearby", SwTokens.titleMedium, TextAlign.Center)
            swFuncLabel("Enable location to connect with people nearby.", SwTokens.bodyMedium, TextAlign.Center)
            swFuncPrimaryButton("Turn On", onAction)
            Box(Modifier.clickable(onClick = onLater).padding(SwTokens.spaceS)) { swFuncLabel("Maybe Later", SwTokens.bodyMedium) }
        }
    }
}

private fun swFuncAskNotifications(
    context: Context,
    launcher: ActivityResultLauncher<String>,
    onOpenSettings: () -> Unit,
) {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
        launcher.launch(Manifest.permission.POST_NOTIFICATIONS)
    } else {
        onOpenSettings()
        context.startActivity(
            Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                .putExtra(Settings.EXTRA_APP_PACKAGE, context.packageName)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
        )
    }
}

private fun Context.swFuncNotificationsOn(): Boolean = NotificationManagerCompat.from(this).areNotificationsEnabled()

private fun Context.swFuncLocationGranted(): Boolean {
    val fine = ContextCompat.checkSelfPermission(this, Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED
    val coarse = ContextCompat.checkSelfPermission(this, Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED
    return fine && coarse
}

private fun Context.swFuncLocationServiceOn(): Boolean {
    val manager = getSystemService(Context.LOCATION_SERVICE) as LocationManager
    val gps = runCatching { manager.isProviderEnabled(LocationManager.GPS_PROVIDER) }.getOrDefault(false)
    val network = runCatching { manager.isProviderEnabled(LocationManager.NETWORK_PROVIDER) }.getOrDefault(false)
    return gps || network
}

private fun Context.swFuncLocationReady(): Boolean = swFuncLocationGranted() && swFuncLocationServiceOn()

private suspend fun swFuncPublishLocation(context: Context, profile: SwProfileUseCase, granted: Boolean) {
    if (!granted) {
        profile.swFuncReportLocation("0.0", "0.0", "", "", "", 0)
        return
    }
    if (BuildConfig.DEBUG) {
        profile.swFuncReportLocation("34.138082", "-118.353338", "United States", "California", "Los Angeles", 1)
        return
    }
    val swVarFix = swFuncCaptureLocation(context)
    if (swVarFix == null) {
        profile.swFuncReportLocation("0.0", "0.0", "", "", "", 1)
        return
    }
    val swVarAddress = withContext(Dispatchers.IO) {
        runCatching { Geocoder(context, Locale.getDefault()).getFromLocation(swVarFix.latitude, swVarFix.longitude, 1)?.firstOrNull() }.getOrNull()
    }
    profile.swFuncReportLocation(
        swVarFix.latitude.toString(),
        swVarFix.longitude.toString(),
        swVarAddress?.countryName.orEmpty(),
        swVarAddress?.adminArea.orEmpty(),
        swVarAddress?.locality.orEmpty(),
        1,
    )
}

private suspend fun swFuncCaptureLocation(context: Context): Location? {
    if (!context.swFuncLocationGranted()) return null
    val manager = context.getSystemService(Context.LOCATION_SERVICE) as LocationManager
    val last = listOf(LocationManager.GPS_PROVIDER, LocationManager.NETWORK_PROVIDER).mapNotNull { provider ->
        runCatching { manager.getLastKnownLocation(provider) }.getOrNull()
    }.maxByOrNull { it.time }
    if (last != null) return last
    val provider = listOf(LocationManager.NETWORK_PROVIDER, LocationManager.GPS_PROVIDER).firstOrNull {
        runCatching { manager.isProviderEnabled(it) }.getOrDefault(false)
    } ?: return null
    return withContext(Dispatchers.Main) {
        withTimeoutOrNull(8000L) {
            suspendCancellableCoroutine { continuation ->
                val listener = object : LocationListener {
                    override fun onLocationChanged(location: Location) {
                        manager.removeUpdates(this)
                        if (continuation.isActive) continuation.resume(location)
                    }
                }
                continuation.invokeOnCancellation { runCatching { manager.removeUpdates(listener) } }
                runCatching { manager.requestLocationUpdates(provider, 0L, 0f, listener) }.onFailure {
                    if (continuation.isActive) continuation.resume(null)
                }
            }
        }
    }
}
