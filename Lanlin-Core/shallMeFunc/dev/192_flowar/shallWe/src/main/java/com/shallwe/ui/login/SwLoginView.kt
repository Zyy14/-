package com.shallwe.ui.login

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.shallwe.data.network.SwEnv
import com.shallwe.domain.auth.SwLoginOutcome
import com.shallwe.domain.auth.SwLoginUseCase
import com.shallwe.module.BuildConfig
import com.shallwe.ui.token.SwLoginTokens
import kotlinx.coroutines.launch
import org.koin.compose.koinInject

@Composable
fun swFuncLoginView(
    onLoggedIn: () -> Unit,
    modifier: Modifier = Modifier,
    loginUseCase: SwLoginUseCase = koinInject(),
) {
    var state by rememberSaveable { mutableStateOf(SwLoginState()) }
    var envOpen by rememberSaveable { mutableStateOf(false) }
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val eventSink: (SwLoginEvent) -> Unit = { event ->
        when (event) {
            is SwLoginEvent.SwEmailChanged -> {
                state = state.copy(swVarForm = state.swVarForm.copy(swVarEmail = event.value))
            }
            is SwLoginEvent.SwPasswordChanged -> {
                state = state.copy(swVarForm = state.swVarForm.copy(swVarPassword = event.value))
            }
            SwLoginEvent.SwDismissDialog -> {
                state = state.copy(swVarDialog = null)
            }
            SwLoginEvent.SwSubmit -> {
                val email = state.swVarForm.swVarEmail.trim()
                val password = state.swVarForm.swVarPassword
                if (email.isEmpty() || password.isEmpty()) {
                    state = state.copy(swVarDialog = SwLoginState.SwDialog.SwMessage("Enter email and password"))
                } else if (!email.matches(Regex("[A-Za-z0-9+_.-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}"))) {
                    state = state.copy(swVarDialog = SwLoginState.SwDialog.SwMessage("Enter a valid email"))
                } else if (!state.swVarForm.swVarSubmitting) {
                    state = state.copy(
                        swVarForm = state.swVarForm.copy(swVarSubmitting = true),
                        swVarDialog = SwLoginState.SwDialog.SwLoading,
                    )
                    scope.launch {
                        when (val outcome = loginUseCase.swFuncExecute(email, password)) {
                            is SwLoginOutcome.SwSuccess -> onLoggedIn()
                            is SwLoginOutcome.SwFailure -> {
                                val banned = outcome.swVarCode == 1104 || outcome.swVarCode in 1120..1149
                                state = state.copy(
                                    swVarForm = state.swVarForm.copy(swVarSubmitting = false),
                                    swVarDialog = if (banned) {
                                        SwLoginState.SwDialog.SwBanned(outcome.swVarMessage ?: "This account is restricted")
                                    } else {
                                        SwLoginState.SwDialog.SwMessage(outcome.swVarMessage ?: "Login failed")
                                    },
                                )
                            }
                        }
                    }
                }
            }
        }
    }

    Box(modifier = modifier.fillMaxSize().background(SwLoginTokens.swVarCanvas)) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(SwLoginTokens.swVarScreenPadding),
            verticalArrangement = Arrangement.spacedBy(SwLoginTokens.swVarStackGap, Alignment.CenterVertically),
        ) {
            Box(
                modifier = Modifier.pointerInput(Unit) {
                    detectTapGestures(onLongPress = {
                        if (BuildConfig.DEBUG && !com.shallwe.host.SwHostConfig.swVarAttached) envOpen = true
                    })
                },
            ) {
                SwLoginTokens.swFuncLabel(
                    com.shallwe.host.SwHostConfig.swVarDisplayName,
                    TextStyle(color = SwLoginTokens.swVarInk, fontFamily = com.shallwe.ui.token.SwFitTokens.swVarFont, fontWeight = FontWeight.Bold, fontSize = 36.sp),
                )
            }
            SwLoginTokens.swFuncLabel(
                if (BuildConfig.DEBUG) "Sign in · ${SwEnv.swFuncServiceType(context)}" else "Sign in with email",
                TextStyle(color = SwLoginTokens.swVarMuted, fontSize = 16.sp),
            )
            SwLoginTokens.swFuncField(
                value = state.swVarForm.swVarEmail,
                onValueChange = { eventSink(SwLoginEvent.SwEmailChanged(it)) },
                placeholder = "Email",
                keyboardType = KeyboardType.Email,
            )
            val typed = state.swVarForm.swVarEmail
            if (typed.contains("@") && !typed.substringAfter("@").contains(".")) {
                androidx.compose.foundation.layout.Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    listOf("gmail.com", "outlook.com", "icloud.com", "yahoo.com").forEach { suffix ->
                        Box(Modifier.clickable { eventSink(SwLoginEvent.SwEmailChanged(typed.substringBefore("@") + "@" + suffix)) }) {
                            SwLoginTokens.swFuncLabel(suffix, TextStyle(color = SwLoginTokens.swVarMuted, fontSize = 12.sp))
                        }
                    }
                }
            }
            SwLoginTokens.swFuncField(
                value = state.swVarForm.swVarPassword,
                onValueChange = { eventSink(SwLoginEvent.SwPasswordChanged(it)) },
                placeholder = "Password",
                visualTransformation = PasswordVisualTransformation(),
                keyboardType = KeyboardType.Password,
                imeAction = ImeAction.Done,
            )
            androidx.compose.foundation.layout.Row(horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                Box(Modifier.clickable(onClick = {
                    context.swFuncOpenLoginLink(com.shallwe.host.SwHostConfig.swVarTermsUrl)
                })) { SwLoginTokens.swFuncLabel("User Agreement", TextStyle(color = SwLoginTokens.swVarMuted, fontSize = 12.sp)) }
                Box(Modifier.clickable(onClick = {
                    context.swFuncOpenLoginLink(com.shallwe.host.SwHostConfig.swVarPrivacyUrl)
                })) { SwLoginTokens.swFuncLabel("Privacy Policy", TextStyle(color = SwLoginTokens.swVarMuted, fontSize = 12.sp)) }
            }
            SwLoginTokens.swFuncPrimaryButton(
                label = if (state.swVarForm.swVarSubmitting) "Signing in" else "Login",
                enabled = !state.swVarForm.swVarSubmitting,
                onClick = { eventSink(SwLoginEvent.SwSubmit) },
            )
        }
        swFuncDialogOverlay(dialog = state.swVarDialog, onDismiss = { eventSink(SwLoginEvent.SwDismissDialog) })
        if (envOpen) {
            swFuncEnvPicker(
                current = SwEnv.swFuncServiceType(context),
                onPick = { type ->
                    SwEnv.swFuncSave(context, type)
                    SwEnv.swFuncRelaunch(context)
                },
                onDismiss = { envOpen = false },
            )
        }
    }
}

@Composable
private fun swFuncEnvPicker(current: String, onPick: (String) -> Unit, onDismiss: () -> Unit) {
    val options = listOf(SwEnv.INNER_182, SwEnv.INNER_183, SwEnv.TEST, SwEnv.PRODUCT)
    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(SwLoginTokens.swVarScrim),
        contentAlignment = Alignment.Center,
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(SwLoginTokens.swVarScreenPadding)
                .background(SwLoginTokens.swVarField, RoundedCornerShape(SwLoginTokens.swVarFieldRadius))
                .padding(20.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            SwLoginTokens.swFuncLabel("Environment")
            options.forEach { type ->
                val label = if (type == current) "$type · current" else type
                Box(Modifier.fillMaxWidth().clickable { onPick(type) }.padding(vertical = 8.dp)) {
                    SwLoginTokens.swFuncLabel(label)
                }
            }
            SwLoginTokens.swFuncPrimaryButton(label = "Cancel", enabled = true, onClick = onDismiss)
        }
    }
}

private fun android.content.Context.swFuncOpenLoginLink(url: String) {
    runCatching { startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(url))) }
}

@Composable
private fun swFuncDialogOverlay(
    dialog: SwLoginState.SwDialog?,
    onDismiss: () -> Unit,
) {
    if (dialog == null) return
    val context = androidx.compose.ui.platform.LocalContext.current
    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(SwLoginTokens.swVarScrim),
        contentAlignment = Alignment.Center,
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(SwLoginTokens.swVarScreenPadding)
                .background(SwLoginTokens.swVarField, RoundedCornerShape(SwLoginTokens.swVarFieldRadius))
                .padding(20.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            when (dialog) {
                SwLoginState.SwDialog.SwLoading -> SwLoginTokens.swFuncLabel("Signing in")
                is SwLoginState.SwDialog.SwMessage -> {
                    SwLoginTokens.swFuncLabel(dialog.swVarText)
                    SwLoginTokens.swFuncPrimaryButton(label = "OK", enabled = true, onClick = onDismiss)
                }
                is SwLoginState.SwDialog.SwBanned -> {
                    SwLoginTokens.swFuncLabel(dialog.swVarText)
                    SwLoginTokens.swFuncLabel(com.shallwe.host.SwHostConfig.swVarCustomerEmail)
                    SwLoginTokens.swFuncPrimaryButton(label = "Copy email", enabled = true, onClick = {
                        val clipboard = context.getSystemService(android.content.Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager
                        clipboard.setPrimaryClip(android.content.ClipData.newPlainText("email", com.shallwe.host.SwHostConfig.swVarCustomerEmail))
                        onDismiss()
                    })
                }
            }
        }
    }
}
