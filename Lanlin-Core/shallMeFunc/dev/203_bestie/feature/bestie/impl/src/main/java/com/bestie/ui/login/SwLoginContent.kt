package com.bestie.ui.login

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.tooling.preview.PreviewParameter
import androidx.compose.ui.tooling.preview.PreviewParameterProvider
import com.bestie.data.network.SwEnv
import com.bestie.domain.auth.SwLoginOutcome
import com.bestie.domain.auth.SwLoginUseCase
import com.bestie.host.SwHostConfig
import com.bestie.impl.BuildConfig
import com.bestie.ui.chrome.swFuncField
import com.bestie.ui.chrome.swFuncLabel
import com.bestie.ui.chrome.swFuncPrimaryButton
import com.bestie.ui.chrome.swFuncScrimDialog
import com.bestie.ui.model.SwUiModel
import com.bestie.ui.model.swFuncIntent
import com.bestie.ui.token.SwTokens
import kotlinx.coroutines.launch

class SwLoginState(
    val swVarTitle: String,
    val swVarHint: String,
    val swVarEmail: String,
    val swVarPassword: String,
    val swVarMessage: String,
    val swVarBusy: Boolean,
    val swVarBanned: Boolean,
    val swVarEnvOpen: Boolean,
    val swVarEnv: String,
    var swVarOnEmail: (String) -> Unit = {},
    var swVarOnPassword: (String) -> Unit = {},
    var swVarOnSubmit: () -> Unit = {},
    var swVarOnEnv: () -> Unit = {},
    var swVarOnPickEnv: (String) -> Unit = {},
    var swVarOnCloseEnv: () -> Unit = {},
    var swVarOnDismiss: () -> Unit = {},
    var swVarOnCopyMail: () -> Unit = {},
    var swVarOnTerms: () -> Unit = {},
    var swVarOnPrivacy: () -> Unit = {},
)

class SwLoginPresenter(
    private val login: SwLoginUseCase,
    private val onSignedIn: () -> Unit,
    private val onWeb: (String, String) -> Unit,
) {
    @Composable
    fun swFuncPresent(): SwUiModel<SwLoginState> {
        val context = LocalContext.current
        val swVarScope = rememberCoroutineScope()
        var swVarEmail by remember { mutableStateOf("") }
        var swVarPassword by remember { mutableStateOf("") }
        var swVarMessage by remember { mutableStateOf("") }
        var swVarBusy by remember { mutableStateOf(false) }
        var swVarBanned by remember { mutableStateOf(false) }
        var swVarEnvOpen by remember { mutableStateOf(false) }
        val debugEnv = BuildConfig.DEBUG && !SwHostConfig.swVarAttached
        val state = SwLoginState(
            swVarTitle = SwHostConfig.swVarDisplayName,
            swVarHint = if (debugEnv) "Sign in · ${SwEnv.swFuncServiceType(context)}" else "Sign in with email",
            swVarEmail = swVarEmail,
            swVarPassword = swVarPassword,
            swVarMessage = swVarMessage,
            swVarBusy = swVarBusy,
            swVarBanned = swVarBanned,
            swVarEnvOpen = swVarEnvOpen,
            swVarEnv = if (debugEnv) SwEnv.swFuncServiceType(context) else "",
        )
        return SwUiModel.SwReady(state.swFuncIntent {
            swVarOnEmail = { swVarEmail = it; swVarMessage = "" }
            swVarOnPassword = { swVarPassword = it; swVarMessage = "" }
            swVarOnEnv = { if (debugEnv) swVarEnvOpen = true }
            swVarOnCloseEnv = { swVarEnvOpen = false }
            swVarOnPickEnv = { type ->
                SwEnv.swFuncSave(context, type)
                SwEnv.swFuncRelaunch(context)
            }
            swVarOnDismiss = { swVarMessage = ""; swVarBanned = false; swVarBusy = false }
            swVarOnCopyMail = {
                val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                clipboard.setPrimaryClip(ClipData.newPlainText("email", SwHostConfig.swVarCustomerEmail))
                swVarMessage = ""
                swVarBanned = false
            }
            swVarOnTerms = { onWeb("Terms of Service", SwHostConfig.swVarTermsUrl) }
            swVarOnPrivacy = { onWeb("Privacy Policy", SwHostConfig.swVarPrivacyUrl) }
            swVarOnSubmit = {
                val typed = swVarEmail.trim()
                when {
                    typed.isEmpty() || swVarPassword.isEmpty() -> swVarMessage = "Enter email and password"
                    !typed.matches(Regex("[A-Za-z0-9+_.-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}")) -> swVarMessage = "Enter a valid email"
                    !swVarBusy -> {
                        swVarBusy = true
                        swVarMessage = ""
                        swVarScope.launch {
                            when (val outcome = login.swFuncExecute(typed, swVarPassword)) {
                                is SwLoginOutcome.SwSuccess -> {
                                    swVarBusy = false
                                    onSignedIn()
                                }
                                is SwLoginOutcome.SwFailure -> {
                                    val restricted = outcome.swVarCode == 1104 || outcome.swVarCode in 1120..1149
                                    swVarBusy = false
                                    swVarBanned = restricted
                                    swVarMessage = outcome.swVarMessage ?: if (restricted) "This account is restricted" else "Login failed"
                                }
                            }
                        }
                    }
                }
            }
        })
    }
}

@Composable
fun swFuncLoginContent(model: SwUiModel<SwLoginState>, modifier: Modifier = Modifier) {
    val state = (model as? SwUiModel.SwReady)?.swVarState ?: return
    Box(modifier.fillMaxSize().background(SwTokens.warmth)) {
        Column(
            Modifier.fillMaxSize().padding(horizontal = SwTokens.spaceL, vertical = SwTokens.spaceXxl),
            verticalArrangement = Arrangement.spacedBy(SwTokens.spaceL),
        ) {
            Box(Modifier.size(SwTokens.spaceXxl).clip(CircleShape).background(SwTokens.glow))
            Box(Modifier.pointerInput(Unit) { detectTapGestures(onLongPress = { state.swVarOnEnv() }) }) {
                swFuncLabel(state.swVarTitle, SwTokens.titleHero)
            }
            swFuncLabel(state.swVarHint, SwTokens.bodyMedium)
            Column(
                Modifier.fillMaxWidth().clip(RoundedCornerShape(SwTokens.radiusL)).background(SwTokens.cream).padding(SwTokens.spaceL),
                verticalArrangement = Arrangement.spacedBy(SwTokens.spaceM),
            ) {
                swFuncField(state.swVarEmail, "Email", state.swVarOnEmail)
                val typed = state.swVarEmail
                if (typed.contains("@") && !typed.substringAfter("@").contains(".")) {
                    Row(horizontalArrangement = Arrangement.spacedBy(SwTokens.spaceS)) {
                        listOf("gmail.com", "outlook.com", "icloud.com", "yahoo.com").forEach { suffix ->
                            Box(Modifier.clickable { state.swVarOnEmail(typed.substringBefore("@") + "@" + suffix) }) {
                                swFuncLabel(suffix, SwTokens.caption.copy(color = SwTokens.pinkGlow, fontWeight = FontWeight.W600))
                            }
                        }
                    }
                }
                swFuncField(state.swVarPassword, "Password", state.swVarOnPassword, PasswordVisualTransformation())
                swFuncPrimaryButton(if (state.swVarBusy) "Signing in" else "Login", state.swVarOnSubmit, enabled = !state.swVarBusy)
            }
            Row(horizontalArrangement = Arrangement.spacedBy(SwTokens.spaceM)) {
                Box(Modifier.clickable(onClick = state.swVarOnTerms)) { swFuncLabel("Terms of Service", SwTokens.caption.copy(color = SwTokens.pinkGlow)) }
                Box(Modifier.clickable(onClick = state.swVarOnPrivacy)) { swFuncLabel("Privacy Policy", SwTokens.caption.copy(color = SwTokens.pinkGlow)) }
            }
        }
        if (state.swVarBusy || state.swVarMessage.isNotEmpty()) {
            swFuncScrimDialog {
                when {
                    state.swVarBusy -> swFuncLabel("Signing in", SwTokens.titleMedium)
                    state.swVarBanned -> {
                        swFuncLabel(state.swVarMessage, SwTokens.bodyLarge.copy(color = SwTokens.white))
                        swFuncLabel(SwHostConfig.swVarCustomerEmail, SwTokens.bodyMedium)
                        swFuncPrimaryButton("Copy email", state.swVarOnCopyMail)
                    }
                    else -> {
                        swFuncLabel(state.swVarMessage, SwTokens.bodyLarge.copy(color = SwTokens.white))
                        swFuncPrimaryButton("OK", state.swVarOnDismiss)
                    }
                }
            }
        }
        if (state.swVarEnvOpen) {
            swFuncScrimDialog {
                swFuncLabel("Environment", SwTokens.titleMedium)
                listOf(SwEnv.INNER_182, SwEnv.INNER_183, SwEnv.TEST, SwEnv.PRODUCT).forEach { type ->
                    val label = if (type == state.swVarEnv) "$type · current" else type
                    Box(Modifier.fillMaxWidth().clickable { state.swVarOnPickEnv(type) }.padding(vertical = SwTokens.spaceS)) {
                        swFuncLabel(label, SwTokens.bodyLarge.copy(color = SwTokens.white))
                    }
                }
                swFuncPrimaryButton("Cancel", state.swVarOnCloseEnv)
            }
        }
    }
}

private class SwLoginPreviewProvider : PreviewParameterProvider<SwUiModel<SwLoginState>> {
    override val values = sequenceOf(
        SwUiModel.SwReady(SwLoginState("Bestie", "Sign in with email", "", "", "", false, false, false, "")),
        SwUiModel.SwReady(SwLoginState("Bestie", "Sign in · TEST", "a@b.co", "", "Enter a valid email", false, false, false, "TEST")),
    )
}

@Preview
@Composable
private fun swFuncLoginPreview(@PreviewParameter(SwLoginPreviewProvider::class) model: SwUiModel<SwLoginState>) {
    swFuncLoginContent(model)
}
