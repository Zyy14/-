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
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.text.BasicTextField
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
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.text.TextStyle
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
    Box(modifier = Modifier.fillMaxSize().background(SwFitTokens.swVarCanvas)) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(horizontal = 24.dp, vertical = 48.dp),
            verticalArrangement = Arrangement.spacedBy(20.dp),
        ) {
            Box(
                Modifier
                    .size(72.dp)
                    .clip(RoundedCornerShape(20.dp))
                    .background(SwFitTokens.swVarPink),
            )
            Box(
                modifier = Modifier.pointerInput(Unit) {
                    detectTapGestures(onLongPress = {
                        if (BuildConfig.DEBUG && !SwHostConfig.swVarAttached) state = state.copy(envOpen = true)
                    })
                },
            ) {
                Text(
                    SwHostConfig.swVarDisplayName,
                    color = SwFitTokens.swVarInk,
                    fontFamily = SwFitTokens.swVarFont,
                    fontWeight = FontWeight.Bold,
                    fontSize = 34.sp,
                )
            }
            Text(
                if (BuildConfig.DEBUG && !SwHostConfig.swVarAttached) "Sign in · ${SwEnv.swFuncServiceType(context)}" else "Sign in with email",
                color = SwFitTokens.swVarMuted,
                fontFamily = SwFitTokens.swVarFont,
                fontSize = 15.sp,
            )
            Column(
                Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(28.dp))
                    .background(Color.White)
                    .padding(20.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp),
            ) {
                swFuncLoginField(state.form.email, "Email", false, ::onEmailChange)
                val typed = state.form.email
                if (typed.contains("@") && !typed.substringAfter("@").contains(".")) {
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        listOf("gmail.com", "outlook.com", "icloud.com", "yahoo.com").forEach { suffix ->
                            Box(Modifier.clickable { onEmailChange(typed.substringBefore("@") + "@" + suffix) }) {
                                Text(suffix, color = SwFitTokens.swVarPink, fontFamily = SwFitTokens.swVarFont, fontSize = 12.sp)
                            }
                        }
                    }
                }
                swFuncLoginField(state.form.password, "Password", true, ::onPasswordChange)
                SwFitTokens.swFuncButton(if (state.form.submitting) "Signing in" else "Login", enabled = !state.form.submitting, onClick = ::onLoginClick)
            }
            Row(horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                Box(Modifier.clickable(onClick = { context.swFuncOpenLoginLink(SwHostConfig.swVarTermsUrl) })) {
                    Text("Terms of Service", color = SwFitTokens.swVarPink, fontFamily = SwFitTokens.swVarFont, fontSize = 13.sp)
                }
                Box(Modifier.clickable(onClick = { context.swFuncOpenLoginLink(SwHostConfig.swVarPrivacyUrl) })) {
                    Text("Privacy Policy", color = SwFitTokens.swVarPink, fontFamily = SwFitTokens.swVarFont, fontSize = 13.sp)
                }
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
private fun swFuncLoginField(value: String, hint: String, password: Boolean, onValue: (String) -> Unit) {
    val shape = RoundedCornerShape(12.dp)
    BasicTextField(
        value = value,
        onValueChange = onValue,
        singleLine = true,
        visualTransformation = if (password) PasswordVisualTransformation() else androidx.compose.ui.text.input.VisualTransformation.None,
        textStyle = TextStyle(color = SwFitTokens.swVarInk, fontFamily = SwFitTokens.swVarFont, fontSize = 16.sp),
        cursorBrush = SolidColor(SwFitTokens.swVarPink),
        keyboardOptions = KeyboardOptions(
            keyboardType = if (password) KeyboardType.Password else KeyboardType.Email,
            imeAction = if (password) ImeAction.Done else ImeAction.Next,
        ),
        modifier = Modifier
            .fillMaxWidth()
            .height(52.dp)
            .background(SwFitTokens.swVarSurface, shape)
            .border(1.dp, SwFitTokens.swVarLine, shape)
            .padding(horizontal = 16.dp),
        decorationBox = { inner ->
            Box(Modifier.fillMaxWidth().height(52.dp), contentAlignment = Alignment.CenterStart) {
                if (value.isEmpty()) Text(hint, color = SwFitTokens.swVarFaint, fontFamily = SwFitTokens.swVarFont, fontSize = 16.sp)
                inner()
            }
        },
    )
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
            SwFitTokens.swFuncSecondaryButton("Cancel", onClick = onDismiss)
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
                    SwFitTokens.swFuncButton("Copy email") {
                        val clipboard = context.getSystemService(android.content.Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager
                        clipboard.setPrimaryClip(android.content.ClipData.newPlainText("email", SwHostConfig.swVarCustomerEmail))
                        onDismiss()
                    }
                }
                else -> {
                    Text(message, color = SwLoginTokens.swVarInk)
                    SwFitTokens.swFuncButton("OK", onClick = onDismiss)
                }
            }
        }
    }
}
