package com.shallwe.ui.shell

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
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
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
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import com.shallwe.domain.social.SwProfileUseCase
import com.shallwe.module.BuildConfig
import com.shallwe.ui.token.SwFitTokens
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.util.Locale
import kotlin.coroutines.resume

private var swVarLocationPrompted = false
private var swVarNotifyPrompted = false

@Composable
fun swFuncDeviceGate(profileUseCase: SwProfileUseCase, chatVisible: Boolean) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var showLocation by remember { mutableStateOf(false) }
    var showService by remember { mutableStateOf(false) }
    var awaitSettings by remember { mutableStateOf(false) }
    var showNotify by remember { mutableStateOf(false) }
    var notifyBanner by remember { mutableStateOf(false) }
    val locationLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { result ->
        showLocation = false
        val granted = result[Manifest.permission.ACCESS_FINE_LOCATION] == true &&
            result[Manifest.permission.ACCESS_COARSE_LOCATION] == true
        scope.launch { swFuncPublishLocation(context, profileUseCase, granted && context.swFuncLocationServiceOn()) }
    }
    val notifyLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {
        scope.launch { profileUseCase.swFuncReportNotify(context.swFuncNotificationsOn()) }
        showNotify = false
        notifyBanner = !context.swFuncNotificationsOn()
    }
    val lifecycleOwner = LocalLifecycleOwner.current
    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event != Lifecycle.Event.ON_RESUME || !awaitSettings) return@LifecycleEventObserver
            awaitSettings = false
            scope.launch {
                swFuncPublishLocation(context, profileUseCase, context.swFuncLocationReady())
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
    }
    LaunchedEffect(Unit) {
        if (swVarLocationPrompted) return@LaunchedEffect
        swVarLocationPrompted = true
        if (context.swFuncLocationReady()) swFuncPublishLocation(context, profileUseCase, true)
        else showLocation = true
    }
    LaunchedEffect(chatVisible) {
        if (!chatVisible || swVarNotifyPrompted) return@LaunchedEffect
        swVarNotifyPrompted = true
        val enabled = context.swFuncNotificationsOn()
        profileUseCase.swFuncReportNotify(enabled)
        if (!enabled) showNotify = true
    }
    if (showLocation) {
        swFuncPromptPage(
            title = "Enable location to discover people nearby",
            body = "Turn on location so people nearby can find you.",
            action = "Turn On",
            later = "Maybe Later",
            onAction = {
                if (!context.swFuncLocationServiceOn()) {
                    showLocation = false
                    showService = true
                } else {
                    locationLauncher.launch(arrayOf(Manifest.permission.ACCESS_COARSE_LOCATION, Manifest.permission.ACCESS_FINE_LOCATION))
                }
            },
            onLater = {
                showLocation = false
                scope.launch { swFuncPublishLocation(context, profileUseCase, false) }
            },
        )
    }
    if (showService) {
        swFuncCenterPrompt(
            title = "Find Nearby",
            body = "Enable location to connect with people nearby.",
            action = "Turn On",
            later = "Maybe Later",
            onAction = {
                showService = false
                awaitSettings = true
                context.startActivity(Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            },
            onLater = {
                showService = false
                scope.launch { swFuncPublishLocation(context, profileUseCase, false) }
            },
        )
    }
    if (showNotify) {
        swFuncCenterPrompt(
            title = "Don't Miss Any Message",
            body = "Enable Notifications to Stay Updated with New Message. You Can Change this in Settings.",
            action = "Enable Push Notifications",
            later = "Maybe Later",
            onAction = {
                showNotify = false
                swFuncAskNotifications(context, notifyLauncher)
            },
            onLater = {
                showNotify = false
                notifyBanner = !context.swFuncNotificationsOn()
            },
        )
    }
    if (notifyBanner && chatVisible && !showNotify) {
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.BottomCenter) {
            Column(
                Modifier
                    .padding(horizontal = 16.dp, vertical = 86.dp)
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(16.dp))
                    .background(SwFitTokens.swVarPanel)
                    .padding(14.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                SwFitTokens.swFuncText("Don't Miss Any Message", TextStyle(color = SwFitTokens.swVarInk, fontSize = 15.sp))
                SwFitTokens.swFuncText(
                    "Enable Notifications to Stay Updated with New Message.",
                    TextStyle(color = SwFitTokens.swVarMuted, fontSize = 13.sp),
                )
                SwFitTokens.swFuncCompactButton("Enable Push Notifications") {
                    swFuncAskNotifications(context, notifyLauncher)
                }
                Box(Modifier.clickable { notifyBanner = false }.padding(4.dp)) {
                    SwFitTokens.swFuncText("Maybe Later", TextStyle(color = SwFitTokens.swVarMuted, fontSize = 13.sp))
                }
            }
        }
    }
}

@Composable
private fun swFuncPromptPage(
    title: String,
    body: String,
    action: String,
    later: String,
    onAction: () -> Unit,
    onLater: () -> Unit,
) {
    Box(
        Modifier
            .fillMaxSize()
            .background(SwFitTokens.swVarScrim)
            .clickable {},
        contentAlignment = Alignment.BottomCenter,
    ) {
        Column(
            Modifier
                .fillMaxWidth()
                .navigationBarsPadding()
                .padding(16.dp)
                .clip(RoundedCornerShape(28.dp))
                .background(SwFitTokens.swVarSurface)
                .padding(horizontal = 22.dp, vertical = 24.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            Box(
                Modifier
                    .size(64.dp)
                    .clip(CircleShape)
                    .background(SwFitTokens.swVarSoul),
                contentAlignment = Alignment.Center,
            ) {
                Canvas(Modifier.size(32.dp)) {
                    val pin = Path().apply {
                        moveTo(size.width * 0.50f, size.height * 0.94f)
                        cubicTo(
                            size.width * 0.06f, size.height * 0.54f,
                            size.width * 0.12f, size.height * 0.04f,
                            size.width * 0.50f, size.height * 0.04f,
                        )
                        cubicTo(
                            size.width * 0.88f, size.height * 0.04f,
                            size.width * 0.94f, size.height * 0.54f,
                            size.width * 0.50f, size.height * 0.94f,
                        )
                        close()
                    }
                    drawPath(pin, SwFitTokens.swVarRose)
                    drawCircle(
                        color = Color.White,
                        radius = size.minDimension * 0.13f,
                        center = Offset(size.width * 0.50f, size.height * 0.36f),
                    )
                }
            }
            SwFitTokens.swFuncText(
                title,
                TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 20.sp, textAlign = TextAlign.Center),
            )
            SwFitTokens.swFuncText(body, TextStyle(color = SwFitTokens.swVarMuted, fontSize = 14.sp, textAlign = TextAlign.Center, lineHeight = 20.sp))
            SwFitTokens.swFuncButton(action, onClick = onAction)
            Box(Modifier.clickable(onClick = onLater).padding(8.dp)) {
                SwFitTokens.swFuncText(later, TextStyle(color = SwFitTokens.swVarRose, fontWeight = FontWeight.SemiBold, fontSize = 14.sp))
            }
        }
    }
}

@Composable
private fun swFuncCenterPrompt(
    title: String,
    body: String,
    action: String,
    later: String,
    onAction: () -> Unit,
    onLater: () -> Unit,
) {
    Box(
        Modifier
            .fillMaxSize()
            .background(SwFitTokens.swVarCanvas.copy(alpha = 0.88f))
            .clickable {},
        contentAlignment = Alignment.Center,
    ) {
        Column(
            Modifier
                .padding(28.dp)
                .fillMaxWidth()
                .clip(RoundedCornerShape(20.dp))
                .background(SwFitTokens.swVarPanel)
                .padding(22.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            SwFitTokens.swFuncText(title, TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontSize = 20.sp, textAlign = TextAlign.Center))
            SwFitTokens.swFuncText(body, TextStyle(color = SwFitTokens.swVarMuted, fontSize = 14.sp, textAlign = TextAlign.Center))
            SwFitTokens.swFuncButton(action, onClick = onAction)
            Box(Modifier.clickable(onClick = onLater).padding(8.dp)) {
                SwFitTokens.swFuncText(later, TextStyle(color = SwFitTokens.swVarMuted, fontSize = 14.sp))
            }
        }
    }
}

private fun swFuncAskNotifications(context: Context, launcher: androidx.activity.result.ActivityResultLauncher<String>) {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
        launcher.launch(Manifest.permission.POST_NOTIFICATIONS)
    } else {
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

private suspend fun swFuncPublishLocation(context: Context, profileUseCase: SwProfileUseCase, granted: Boolean) {
    if (!granted) {
        profileUseCase.swFuncReportLocation("0.0", "0.0", "", "", "", 0)
        return
    }
    if (BuildConfig.DEBUG) {
        profileUseCase.swFuncReportLocation("34.138082", "-118.353338", "United States", "California", "Los Angeles", 1)
        return
    }
    val location = swFuncCaptureLocation(context)
    if (location == null) {
        profileUseCase.swFuncReportLocation("0.0", "0.0", "", "", "", 1)
        return
    }
    val address = withContext(Dispatchers.IO) {
        runCatching {
            Geocoder(context, Locale.getDefault()).getFromLocation(location.latitude, location.longitude, 1)?.firstOrNull()
        }.getOrNull()
    }
    profileUseCase.swFuncReportLocation(
        location.latitude.toString(),
        location.longitude.toString(),
        address?.countryName.orEmpty(),
        address?.adminArea.orEmpty(),
        address?.locality.orEmpty(),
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
    val provider = listOf(LocationManager.NETWORK_PROVIDER, LocationManager.GPS_PROVIDER)
        .firstOrNull { runCatching { manager.isProviderEnabled(it) }.getOrDefault(false) }
        ?: return null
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
                runCatching {
                    manager.requestLocationUpdates(provider, 0L, 0f, listener)
                }.onFailure {
                    if (continuation.isActive) continuation.resume(null)
                }
            }
        }
    }
}
