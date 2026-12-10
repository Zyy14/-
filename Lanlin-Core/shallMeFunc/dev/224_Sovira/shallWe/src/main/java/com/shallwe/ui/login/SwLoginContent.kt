package com.shallwe.ui.login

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
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.foundation.text.KeyboardOptions
import com.shallwe.data.network.SwEnv
import com.shallwe.di.SwInject
import com.shallwe.domain.auth.SwLoginOutcome
import com.shallwe.domain.auth.SwLoginUseCase
import com.shallwe.host.SwHostConfig
import com.shallwe.module.BuildConfig
import com.shallwe.ui.shell.SwNavigator
import com.shallwe.ui.shell.SwScreen
import com.shallwe.ui.token.SwFitTokens
import com.shallwe.ui.token.SwLoginTokens
import com.shallwe.ui.token.swFuncGlass
import kotlinx.coroutines.launch
import kotlinx.parcelize.Parcelize

@Parcelize
private data class SwLoginState(
    val form: Form = Form(),
    val loading: Boolean = false,
    val message: String = "",
    val banned: Boolean = false,
    val envOpen: Boolean = false,
) : android.os.Parcelable {
    @Parcelize
    data class Form(
        val email: String = "",
        val password: String = "",
        val submitting: Boolean = false,
    ) : android.os.Parcelable
}

@Composable
fun SwLoginContent(navigator: SwNavigator) {
    val loginUseCase = remember { SwInject.graph.loginUseCase }
    var state by rememberSaveable { mutableStateOf(SwLoginState()) }
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    fun onEmailChange(value: String) {
        state = state.copy(form = state.form.copy(email = value), message = "")
    }
    fun onPasswordChange(value: String) {
        state = state.copy(form = state.form.copy(password = value), message = "")
    }
    fun onDismiss() {
        state = state.copy(loading = false, message = "", banned = false)
    }
    fun onLoginClick() {
        val typed = state.form.email.trim()
        if (typed.isEmpty() || state.form.password.isEmpty()) {
            state = state.copy(message = "Enter email and password")
        } else if (!typed.matches(Regex("[A-Za-z0-9+_.-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}"))) {
            state = state.copy(message = "Enter a valid email")
        } else if (!state.form.submitting) {
            state = state.copy(form = state.form.copy(submitting = true), loading = true, message = "")
            scope.launch {
                when (val outcome = loginUseCase.swFuncExecute(typed, state.form.password)) {
                    is SwLoginOutcome.SwSuccess -> {
                        state = state.copy(form = state.form.copy(submitting = false), loading = false)
                        navigator.resetRoot(SwScreen.Tabs)
                    }
                    is SwLoginOutcome.SwFailure -> {
                        val restricted = outcome.swVarCode == 1104 || outcome.swVarCode in 1120..1149
                        state = state.copy(
                            form = state.form.copy(submitting = false),
                            loading = false,
                            banned = restricted,
                            message = outcome.swVarMessage ?: if (restricted) "This account is restricted" else "Login failed",
                        )
                    }
                }
            }
        }
    }
    Box(modifier = Modifier.fillMaxSize().background(SwFitTokens.swVarBackdrop), contentAlignment = Alignment.Center) {
        Column(
            modifier = Modifier
                .padding(SwLoginTokens.swVarScreenPadding)
                .swFuncGlass(24.dp)
                .padding(24.dp),
            verticalArrangement = Arrangement.spacedBy(SwLoginTokens.swVarStackGap),
        ) {
            Box(
                modifier = Modifier.pointerInput(Unit) {
                    detectTapGestures(onLongPress = {
                        if (BuildConfig.DEBUG && !SwHostConfig.swVarAttached) state = state.copy(envOpen = true)
                    })
                },
            ) {
                Text(
                    SwHostConfig.swVarDisplayName,
                    color = SwLoginTokens.swVarInk,
                    fontFamily = SwFitTokens.swVarFont,
                    fontWeight = FontWeight.Bold,
                    fontSize = 36.sp,
                )
            }
            Text(
                if (BuildConfig.DEBUG) "Sign in · ${SwEnv.swFuncServiceType(context)}" else "Sign in with email",
                color = SwLoginTokens.swVarMuted,
                fontSize = 16.sp,
            )
            OutlinedTextField(
                value = state.form.email,
                onValueChange = ::onEmailChange,
                modifier = Modifier.fillMaxWidth(),
                placeholder = { Text("Email") },
                singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email, imeAction = ImeAction.Next),
            )
            val typed = state.form.email
            if (typed.contains("@") && !typed.substringAfter("@").contains(".")) {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    listOf("gmail.com", "outlook.com", "icloud.com", "yahoo.com").forEach { suffix ->
                        Box(Modifier.clickable { onEmailChange(typed.substringBefore("@") + "@" + suffix) }) {
                            Text(suffix, color = SwLoginTokens.swVarMuted, fontSize = 12.sp)
                        }
                    }
                }
            }
            OutlinedTextField(
                value = state.form.password,
                onValueChange = ::onPasswordChange,
                modifier = Modifier.fillMaxWidth(),
                placeholder = { Text("Password") },
                singleLine = true,
                visualTransformation = PasswordVisualTransformation(),
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password, imeAction = ImeAction.Done),
            )
            Row(horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                Box(Modifier.clickable(onClick = { context.swFuncOpenLoginLink(SwHostConfig.swVarTermsUrl) })) {
                    Text("User Agreement", color = SwLoginTokens.swVarMuted, fontSize = 12.sp)
                }
                Box(Modifier.clickable(onClick = { context.swFuncOpenLoginLink(SwHostConfig.swVarPrivacyUrl) })) {
                    Text("Privacy Policy", color = SwLoginTokens.swVarMuted, fontSize = 12.sp)
                }
            }
            Button(
                onClick = ::onLoginClick,
                enabled = !state.form.submitting,
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(25.dp),
                colors = ButtonDefaults.buttonColors(containerColor = SwLoginTokens.swVarAccent, contentColor = SwLoginTokens.swVarAccentInk),
            ) {
                Text(if (state.form.submitting) "Signing in" else "Login")
            }
        }
        swFuncLoginDialog(state.loading, state.message, state.banned, ::onDismiss)
        if (state.envOpen) {
            swFuncEnvPicker(
                current = SwEnv.swFuncServiceType(context),
                onPick = { type ->
                    SwEnv.swFuncSave(context, type)
                    SwEnv.swFuncRelaunch(context)
                },
                onDismiss = { state = state.copy(envOpen = false) },
            )
        }
    }
}

@Composable
private fun swFuncEnvPicker(current: String, onPick: (String) -> Unit, onDismiss: () -> Unit) {
    val options = listOf(SwEnv.INNER_182, SwEnv.INNER_183, SwEnv.TEST, SwEnv.PRODUCT)
    Box(
        modifier = Modifier.fillMaxSize().background(SwLoginTokens.swVarScrim),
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
            Text("Environment", color = SwLoginTokens.swVarInk, fontSize = 16.sp)
            options.forEach { type ->
                val label = if (type == current) "$type · current" else type
                Box(Modifier.fillMaxWidth().clickable { onPick(type) }.padding(vertical = 8.dp)) {
                    Text(label, color = SwLoginTokens.swVarInk)
                }
            }
            Button(onClick = onDismiss, modifier = Modifier.fillMaxWidth()) { Text("Cancel") }
        }
    }
}

private fun android.content.Context.swFuncOpenLoginLink(url: String) {
    runCatching { startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(url))) }
}

@Composable
private fun swFuncLoginDialog(loading: Boolean, message: String, banned: Boolean, onDismiss: () -> Unit) {
    if (!loading && message.isEmpty()) return
    val context = LocalContext.current
    Box(
        modifier = Modifier.fillMaxSize().background(SwLoginTokens.swVarScrim),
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
            when {
                loading -> Text("Signing in", color = SwLoginTokens.swVarInk)
                banned -> {
                    Text(message, color = SwLoginTokens.swVarInk)
                    Text(SwHostConfig.swVarCustomerEmail, color = SwLoginTokens.swVarMuted)
                    Button(onClick = {
                        val clipboard = context.getSystemService(android.content.Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager
                        clipboard.setPrimaryClip(android.content.ClipData.newPlainText("email", SwHostConfig.swVarCustomerEmail))
                        onDismiss()
                    }) { Text("Copy email") }
                }
                else -> {
                    Text(message, color = SwLoginTokens.swVarInk)
                    Button(onClick = onDismiss) { Text("OK") }
                }
            }
        }
    }
}
