package com.whispr.ui.profile

import android.Manifest
import android.content.Intent
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.CameraAlt
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material.icons.outlined.Description
import androidx.compose.material.icons.outlined.Edit
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.material.icons.outlined.Feedback
import androidx.compose.material.icons.outlined.Info
import androidx.compose.material.icons.outlined.Logout
import androidx.compose.material.icons.outlined.Person
import androidx.compose.material.icons.outlined.Place
import androidx.compose.material.icons.outlined.Policy
import androidx.compose.material.icons.outlined.Star
import androidx.compose.material.icons.outlined.Visibility
import androidx.compose.material.icons.outlined.Block
import androidx.compose.material.icons.outlined.Bolt
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.foundation.Image
import androidx.compose.ui.graphics.ColorFilter
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.tooling.preview.PreviewParameter
import androidx.compose.ui.tooling.preview.PreviewParameterProvider
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import com.whispr.domain.social.SwActionResult
import com.whispr.domain.social.SwProfileSnapshot
import com.whispr.domain.social.SwProfileUseCase
import com.whispr.host.SwHostConfig
import com.whispr.net.ext.SwRechargeType
import com.whispr.ui.chrome.Avatar
import com.whispr.ui.chrome.PrimaryButton
import com.whispr.ui.chrome.ScreenBackground
import com.whispr.ui.chrome.SubpageHeader
import com.whispr.ui.chrome.SectionCard
import com.whispr.ui.chrome.SettingRow
import com.whispr.ui.chrome.StatusBlock
import com.whispr.ui.chrome.TokenText
import com.whispr.ui.chrome.TrackLoading
import com.whispr.ui.shell.captureLocation
import com.whispr.ui.shell.locationEnabled
import com.whispr.ui.shell.locationGranted
import com.whispr.ui.token.LocalTokens
import com.whispr.ui.token.SwTokens
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

data class SwProfileState(
    val profile: SwProfileSnapshot = SwProfileSnapshot(),
    val confirmDelete: Boolean = false,
    val confirmSignOut: Boolean = false,
    val notice: String = "",
    val version: String = "1.0.0",
    val blockedOpen: Boolean = false,
    val blocked: List<com.whispr.domain.social.SwBlockedPerson> = emptyList(),
)

sealed interface SwProfileUiModel {
    data object SwLoading : SwProfileUiModel
    data class SwReady(val state: SwProfileState) : SwProfileUiModel
    data class SwError(val message: String) : SwProfileUiModel
}

class SwProfilePresenter(
    private val useCase: SwProfileUseCase,
    private val onEdit: () -> Unit,
    private val onVisitors: () -> Unit,
    private val onFeedback: () -> Unit,
    private val onWeb: (String, String) -> Unit,
    private val onPay: (String, String) -> Unit,
    private val onSessionEnded: () -> Unit,
    private val onDetail: (String) -> Unit,
) {
    var uiModel by mutableStateOf<SwProfileUiModel>(SwProfileUiModel.SwLoading)
        private set
    private var started = false
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)

    fun start() {
        if (started) return
        started = true
        scope.launch { load() }
    }

    fun intent(block: SwProfileIntent.() -> Unit) {
        val ready = (uiModel as? SwProfileUiModel.SwReady)?.state ?: SwProfileState()
        SwProfileIntent(
            onRetry = { scope.launch { load() } },
            onEdit = onEdit,
            onVisitors = onVisitors,
            onBlocked = { update(ready.copy(blockedOpen = true, blocked = useCase.swFuncBlocked())) },
            onCloseBlocked = { update(ready.copy(blockedOpen = false)) },
            onFeedback = onFeedback,
            onPrivacy = { onWeb("Privacy Policy", SwHostConfig.swVarPrivacyUrl) },
            onTerms = { onWeb("User Agreement", SwHostConfig.swVarTermsUrl) },
            onPremium = { onPay(SwRechargeType.VIP, "profile_vip") },
            onFlash = { onPay(SwRechargeType.FLC, "profile_fc") },
            onAskDelete = { scope.launch { askDelete() } },
            onConfirmDelete = { scope.launch { confirmDelete() } },
            onCancelDelete = { update(ready.copy(confirmDelete = false)) },
            onAskSignOut = { update(ready.copy(confirmSignOut = true)) },
            onConfirmSignOut = { scope.launch { signOut() } },
            onCancelSignOut = { update(ready.copy(confirmSignOut = false)) },
            onSelf = { if (ready.profile.swVarUserId.isNotBlank()) onDetail(ready.profile.swVarUserId) },
            onReportLocation = { lat, lng, country, state, city, granted ->
                scope.launch { useCase.swFuncReportLocation(lat, lng, country, state, city, granted) }
            },
        ).block()
    }

    private suspend fun load() {
        uiModel = SwProfileUiModel.SwLoading
        uiModel = try {
            SwProfileUiModel.SwReady(SwProfileState(useCase.swFuncLoad()))
        } catch (error: Exception) {
            SwProfileUiModel.SwError(error.message ?: "Couldn't load profile")
        }
    }

    private fun update(state: SwProfileState) { uiModel = SwProfileUiModel.SwReady(state) }

    private suspend fun askDelete() {
        val ready = (uiModel as? SwProfileUiModel.SwReady)?.state ?: return
        val notice = runCatching { useCase.swFuncDeleteNotice() }.getOrDefault("Delete this account? This cannot be undone.")
        update(ready.copy(confirmDelete = true, notice = notice))
    }

    private suspend fun confirmDelete() {
        val ready = (uiModel as? SwProfileUiModel.SwReady)?.state ?: return
        when (val result = useCase.swFuncDeleteAccount()) {
            is SwActionResult.SwFailed -> update(ready.copy(confirmDelete = false, notice = result.swVarMessage))
            else -> onSessionEnded()
        }
    }

    private suspend fun signOut() {
        useCase.swFuncSignOut()
        onSessionEnded()
    }
}

class SwProfileIntent(
    val onRetry: () -> Unit,
    val onEdit: () -> Unit,
    val onVisitors: () -> Unit,
    val onBlocked: () -> Unit,
    val onCloseBlocked: () -> Unit,
    val onFeedback: () -> Unit,
    val onPrivacy: () -> Unit,
    val onTerms: () -> Unit,
    val onPremium: () -> Unit,
    val onFlash: () -> Unit,
    val onAskDelete: () -> Unit,
    val onConfirmDelete: () -> Unit,
    val onCancelDelete: () -> Unit,
    val onAskSignOut: () -> Unit,
    val onConfirmSignOut: () -> Unit,
    val onCancelSignOut: () -> Unit,
    val onSelf: () -> Unit,
    val onReportLocation: (lat: String, lng: String, country: String, state: String, city: String, granted: Int) -> Unit,
)

@Composable
fun ProfileContent(model: SwProfileUiModel, intent: (SwProfileIntent.() -> Unit) -> Unit) {
    val tokens = LocalTokens.current
    ScreenBackground {
        when (model) {
            SwProfileUiModel.SwLoading -> Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { TrackLoading() }
            is SwProfileUiModel.SwError -> StatusBlock(Icons.Outlined.ErrorOutline, "Something went wrong", model.message, "Retry") { intent { onRetry() } }
            is SwProfileUiModel.SwReady -> {
                val profile = model.state.profile
                val context = LocalContext.current
                val scope = rememberCoroutineScope()
                val lifecycleOwner = LocalLifecycleOwner.current
                var locationOn by remember { mutableStateOf(locationGranted(context)) }
                var findNearby by remember { mutableStateOf(false) }
                val locationLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { result ->
                    val granted = result[Manifest.permission.ACCESS_FINE_LOCATION] == true || result[Manifest.permission.ACCESS_COARSE_LOCATION] == true
                    locationOn = granted
                    scope.launch {
                        val place = captureLocation(context)
                        intent { onReportLocation(place.lat, place.lng, place.country, place.state, place.city, place.granted) }
                    }
                }
                DisposableEffect(lifecycleOwner) {
                    val observer = LifecycleEventObserver { _, event ->
                        if (event == Lifecycle.Event.ON_RESUME) locationOn = locationGranted(context)
                    }
                    lifecycleOwner.lifecycle.addObserver(observer)
                    onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
                }
                Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(bottom = 120.dp)) {
                    Column(Modifier.fillMaxWidth().padding(tokens.spaceLarge), horizontalAlignment = Alignment.CenterHorizontally) {
                        Box(Modifier.clickable { intent { onEdit() } }) {
                            Avatar(profile.swVarAvatar, profile.swVarNickname.ifBlank { "Guest" }, tokens.avatarXLarge + 16.dp)
                            Box(Modifier.align(Alignment.BottomEnd).size(32.dp).clip(CircleShape).background(tokens.textAccent), contentAlignment = Alignment.Center) {
                                Image(Icons.Outlined.CameraAlt, contentDescription = "Edit avatar", modifier = Modifier.size(16.dp), colorFilter = ColorFilter.tint(tokens.backgroundStart))
                            }
                        }
                        Box(Modifier.padding(top = tokens.spaceMedium).clickable { intent { onSelf() } }) {
                            TokenText(profile.swVarNickname.ifBlank { "Guest" }, tokens.pageTitle)
                        }
                    }
                    SectionCard("Settings") {
                        SettingRow(Icons.Outlined.Person, "Edit Profile", onClick = { intent { onEdit() } })
                        SettingRow(Icons.Outlined.Star, "Premium", onClick = { intent { onPremium() } })
                        SettingRow(Icons.Outlined.Bolt, "Flash Chat", onClick = { intent { onFlash() } })
                        SettingRow(Icons.Outlined.Visibility, "Visitors", trailing = profile.swVarVisitorCount.takeIf { it > 0 }?.toString(), onClick = { intent { onVisitors() } })
                        SettingRow(Icons.Outlined.Place, "Location", trailing = if (locationOn) "On" else "Turn on", onClick = {
                            if (locationOn) return@SettingRow
                            if (!locationEnabled(context)) findNearby = true
                            else locationLauncher.launch(arrayOf(Manifest.permission.ACCESS_COARSE_LOCATION, Manifest.permission.ACCESS_FINE_LOCATION))
                        })
                    }
                    SectionCard("Privacy & Security") {
                        SettingRow(Icons.Outlined.Policy, "Privacy Policy", onClick = { intent { onPrivacy() } })
                        SettingRow(Icons.Outlined.Description, "User Agreement", onClick = { intent { onTerms() } })
                        SettingRow(Icons.Outlined.Logout, "Sign out", onClick = { intent { onAskSignOut() } })
                        SettingRow(Icons.Outlined.Delete, "Delete account", onClick = { intent { onAskDelete() } })
                    }
                    SectionCard("About") {
                        SettingRow(Icons.Outlined.Info, "Version", trailing = model.state.version, onClick = {})
                        SettingRow(Icons.Outlined.Feedback, "Feedback", onClick = { intent { onFeedback() } })
                    }
                }
                if (model.state.confirmDelete || model.state.confirmSignOut) {
                    val deleting = model.state.confirmDelete
                    Box(Modifier.fillMaxSize().background(tokens.shadow), contentAlignment = Alignment.Center) {
                        Column(Modifier.padding(tokens.spaceLarge).clip(RoundedCornerShape(tokens.radiusLarge)).background(tokens.cardBase).padding(tokens.spaceLarge), verticalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(tokens.spaceSmall)) {
                            TokenText(if (deleting) "Delete account" else "Sign out", tokens.pageTitle)
                            TokenText(if (deleting) model.state.notice.ifBlank { "Delete this account? This cannot be undone." } else "Sign out of ${SwHostConfig.swVarDisplayName}?", tokens.cardSubtitle)
                            PrimaryButton(if (deleting) "Delete" else "Sign out") { intent { if (deleting) onConfirmDelete() else onConfirmSignOut() } }
                            Box(Modifier.clickable { intent { if (deleting) onCancelDelete() else onCancelSignOut() } }.padding(tokens.spaceSmall)) {
                                TokenText("Cancel", tokens.listTitle.copy(color = tokens.textAccent))
                            }
                        }
                    }
                }
                if (findNearby) {
                    Box(Modifier.fillMaxSize().background(tokens.shadow), contentAlignment = Alignment.Center) {
                        Column(Modifier.padding(tokens.spaceLarge).clip(RoundedCornerShape(tokens.radiusLarge)).background(tokens.cardBase).padding(tokens.spaceLarge), verticalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(tokens.spaceSmall)) {
                            TokenText("Find Nearby", tokens.pageTitle)
                            TokenText("Enable location to connect with people nearby.", tokens.cardSubtitle)
                            PrimaryButton("Turn On") {
                                findNearby = false
                                context.startActivity(Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS))
                            }
                            Box(Modifier.clickable { findNearby = false }.padding(tokens.spaceSmall)) {
                                TokenText("Cancel", tokens.listTitle.copy(color = tokens.textAccent))
                            }
                        }
                    }
                }
            }
        }
    }
}

private class SwProfilePreviewProvider : PreviewParameterProvider<SwProfileUiModel> {
    override val values = sequenceOf(SwProfileUiModel.SwReady(SwProfileState(SwProfileSnapshot(swVarNickname = "Guest"))), SwProfileUiModel.SwError("Offline"))
}

@Preview
@Composable
private fun ProfilePreview(@PreviewParameter(SwProfilePreviewProvider::class) model: SwProfileUiModel) {
    androidx.compose.runtime.CompositionLocalProvider(LocalTokens provides SwTokens.whispr()) {
        ProfileContent(model) {}
    }
}
