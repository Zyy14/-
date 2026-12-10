package com.whispr.ui.login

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
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.tooling.preview.PreviewParameter
import androidx.compose.ui.tooling.preview.PreviewParameterProvider
import androidx.compose.ui.unit.dp
import com.whispr.data.network.SwEnv
import com.whispr.domain.auth.SwLoginOutcome
import com.whispr.domain.auth.SwLoginUseCase
import com.whispr.host.SwHostConfig
import com.whispr.impl.BuildConfig
import com.whispr.ui.chrome.Field
import com.whispr.ui.chrome.PrimaryButton
import com.whispr.ui.chrome.ScreenBackground
import com.whispr.ui.chrome.TokenText
import com.whispr.ui.token.LocalTokens
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

data class SwLoginState(
    val email: String = "",
    val password: String = "",
    val submitting: Boolean = false,
    val message: String = "",
    val banned: Boolean = false,
    val envOpen: Boolean = false,
)

sealed interface SwLoginUiModel {
    data class SwLoading(val state: SwLoginState) : SwLoginUiModel
    data class SwReady(val state: SwLoginState) : SwLoginUiModel
    data class SwError(val message: String, val banned: Boolean, val state: SwLoginState) : SwLoginUiModel
}

class SwLoginPresenter(
    private val useCase: SwLoginUseCase,
    private val onSuccess: () -> Unit,
) {
    var uiModel by mutableStateOf<SwLoginUiModel>(SwLoginUiModel.SwReady(SwLoginState()))
        private set
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private val state: SwLoginState
        get() = when (val model = uiModel) {
            is SwLoginUiModel.SwLoading -> model.state
            is SwLoginUiModel.SwReady -> model.state
            is SwLoginUiModel.SwError -> model.state
        }

    fun intent(block: SwLoginIntent.() -> Unit) {
        SwLoginIntent(
            onEmail = { update(state.copy(email = it, message = "")) },
            onPassword = { update(state.copy(password = it, message = "")) },
            onSubmit = { submit() },
            onDismiss = {
                uiModel = SwLoginUiModel.SwReady(state.copy(message = "", banned = false, submitting = false))
            },
            onEnv = { update(state.copy(envOpen = it)) },
        ).block()
    }

    private fun update(next: SwLoginState) { uiModel = SwLoginUiModel.SwReady(next) }

    private fun submit() {
        val email = state.email.trim()
        if (email.isEmpty() || state.password.isEmpty()) {
            update(state.copy(message = "Enter email and password"))
            return
        }
        if (!email.matches(Regex("[A-Za-z0-9+_.-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}"))) {
            update(state.copy(message = "Enter a valid email"))
            return
        }
        if (state.submitting) return
        val password = state.password
        uiModel = SwLoginUiModel.SwLoading(state.copy(submitting = true, message = ""))
        scope.launch {
            when (val outcome = useCase.swFuncExecute(email, password)) {
                is SwLoginOutcome.SwSuccess -> {
                    uiModel = SwLoginUiModel.SwReady(state.copy(submitting = false))
                    onSuccess()
                }
                is SwLoginOutcome.SwFailure -> {
                    val restricted = outcome.swVarCode == 1104 || outcome.swVarCode in 1120..1149
                    val message = outcome.swVarMessage ?: if (restricted) "This account is restricted" else "Login failed"
                    uiModel = SwLoginUiModel.SwError(
                        message = message,
                        banned = restricted,
                        state = state.copy(submitting = false, banned = restricted, message = ""),
                    )
                }
            }
        }
    }
}

class SwLoginIntent(
    val onEmail: (String) -> Unit,
    val onPassword: (String) -> Unit,
    val onSubmit: () -> Unit,
    val onDismiss: () -> Unit,
    val onEnv: (Boolean) -> Unit,
)

@Composable
fun LoginContent(model: SwLoginUiModel, intent: (SwLoginIntent.() -> Unit) -> Unit) {
    val tokens = LocalTokens.current
    val ready = when (model) {
        is SwLoginUiModel.SwLoading -> model.state
        is SwLoginUiModel.SwReady -> model.state
        is SwLoginUiModel.SwError -> model.state
    }
    val context = LocalContext.current
    ScreenBackground {
        Column(
            Modifier.fillMaxSize().padding(horizontal = tokens.spaceLarge, vertical = tokens.spaceXXLarge),
            verticalArrangement = Arrangement.spacedBy(tokens.spaceMedium),
        ) {
            Box(Modifier.pointerInput(Unit) {
                detectTapGestures(onLongPress = {
                    if (BuildConfig.DEBUG && !SwHostConfig.swVarAttached) intent { onEnv(true) }
                })
            }) {
                TokenText(SwHostConfig.swVarDisplayName, tokens.heroTitle)
            }
            TokenText(
                if (BuildConfig.DEBUG && !SwHostConfig.swVarAttached) "Sign in · ${SwEnv.swFuncServiceType(context)}" else "Sign in with email",
                tokens.cardSubtitle,
            )
            Column(
                Modifier.fillMaxWidth().clip(RoundedCornerShape(tokens.radiusLarge)).background(tokens.cardBase.copy(alpha = 0.55f)).padding(tokens.spaceMedium),
                verticalArrangement = Arrangement.spacedBy(tokens.spaceSmall),
            ) {
                Field(ready.email, "Email", { intent { onEmail(it) } })
                val typed = ready.email
                if (typed.contains("@") && !typed.substringAfter("@").contains(".")) {
                    Row(horizontalArrangement = Arrangement.spacedBy(tokens.spaceSmall)) {
                        listOf("gmail.com", "outlook.com", "icloud.com", "yahoo.com").forEach { suffix ->
                            Box(Modifier.clickable { intent { onEmail(typed.substringBefore("@") + "@" + suffix) } }) {
                                TokenText(suffix, tokens.moodTag.copy(color = tokens.textAccent))
                            }
                        }
                    }
                }
                Field(ready.password, "Password", { intent { onPassword(it) } }, password = true)
                PrimaryButton(if (ready.submitting) "Signing in" else "Login", enabled = !ready.submitting) { intent { onSubmit() } }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(tokens.spaceMedium)) {
                Box(Modifier.clickable { context.openLink(SwHostConfig.swVarTermsUrl) }) { TokenText("Terms of Service", tokens.listDescription.copy(color = tokens.textAccent)) }
                Box(Modifier.clickable { context.openLink(SwHostConfig.swVarPrivacyUrl) }) { TokenText("Privacy Policy", tokens.listDescription.copy(color = tokens.textAccent)) }
            }
        }
        val failure = model as? SwLoginUiModel.SwError
        if (model is SwLoginUiModel.SwLoading || failure != null || ready.message.isNotEmpty()) {
            Box(Modifier.fillMaxSize().background(tokens.shadow), contentAlignment = Alignment.Center) {
                Column(
                    Modifier.padding(tokens.spaceLarge).fillMaxWidth().clip(RoundedCornerShape(tokens.radiusLarge)).background(tokens.cardBase).padding(tokens.spaceMedium),
                    verticalArrangement = Arrangement.spacedBy(tokens.spaceSmall),
                ) {
                    TokenText(
                        when {
                            model is SwLoginUiModel.SwLoading -> "Signing in"
                            failure != null -> failure.message
                            else -> ready.message
                        },
                        tokens.listTitle,
                        align = TextAlign.Center,
                    )
                    if (failure?.banned == true) {
                        TokenText(SwHostConfig.swVarCustomerEmail, tokens.cardSubtitle)
                        PrimaryButton("Copy email") {
                            val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                            clipboard.setPrimaryClip(ClipData.newPlainText("email", SwHostConfig.swVarCustomerEmail))
                            intent { onDismiss() }
                        }
                    } else if (model !is SwLoginUiModel.SwLoading) {
                        PrimaryButton("OK") { intent { onDismiss() } }
                    }
                }
            }
        }
        if (ready.envOpen) {
            val options = listOf(SwEnv.INNER_182, SwEnv.INNER_183, SwEnv.TEST, SwEnv.PRODUCT)
            val current = SwEnv.swFuncServiceType(context)
            Box(Modifier.fillMaxSize().background(tokens.shadow), contentAlignment = Alignment.Center) {
                Column(
                    Modifier.padding(tokens.spaceLarge).fillMaxWidth().clip(RoundedCornerShape(tokens.radiusLarge)).background(tokens.backgroundEnd).padding(tokens.spaceMedium),
                    verticalArrangement = Arrangement.spacedBy(tokens.spaceSmall),
                ) {
                    TokenText("Environment", tokens.listTitle)
                    options.forEach { type ->
                        Box(Modifier.fillMaxWidth().clickable {
                            SwEnv.swFuncSave(context, type)
                            SwEnv.swFuncRelaunch(context)
                        }.padding(vertical = tokens.spaceSmall)) {
                            TokenText(if (type == current) "$type · current" else type, tokens.listTitle)
                        }
                    }
                    PrimaryButton("Cancel") { intent { onEnv(false) } }
                }
            }
        }
    }
}

private fun Context.openLink(url: String) {
    runCatching { startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(url))) }
}

private class SwLoginPreviewProvider : PreviewParameterProvider<SwLoginUiModel> {
    override val values = sequenceOf(
        SwLoginUiModel.SwReady(SwLoginState(email = "a@b.co")),
        SwLoginUiModel.SwLoading(SwLoginState(email = "a@b.co", submitting = true)),
        SwLoginUiModel.SwError("Login failed", false, SwLoginState(email = "a@b.co")),
    )
}

@Preview
@Composable
private fun LoginPreview(@PreviewParameter(SwLoginPreviewProvider::class) model: SwLoginUiModel) {
    androidx.compose.runtime.CompositionLocalProvider(LocalTokens provides com.whispr.ui.token.SwTokens.whispr()) {
        LoginContent(model) {}
    }
}
