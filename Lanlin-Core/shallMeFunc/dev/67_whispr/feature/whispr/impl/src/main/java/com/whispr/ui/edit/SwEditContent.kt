package com.whispr.ui.edit

import android.content.Context
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.tooling.preview.PreviewParameter
import androidx.compose.ui.tooling.preview.PreviewParameterProvider
import com.whispr.domain.social.SwActionResult
import com.whispr.domain.social.SwProfileSnapshot
import com.whispr.domain.social.SwProfileUseCase
import com.whispr.ui.chrome.Avatar
import com.whispr.ui.chrome.Field
import com.whispr.ui.chrome.PrimaryButton
import com.whispr.ui.chrome.ScreenBackground
import com.whispr.ui.chrome.StatusBlock
import com.whispr.ui.chrome.SubpageHeader
import com.whispr.ui.chrome.TokenText
import com.whispr.ui.chrome.TrackLoading
import com.whispr.ui.token.LocalTokens
import com.whispr.ui.token.SwTokens
import java.io.File
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

data class SwEditState(val nickname: String, val about: String, val avatar: String, val notice: String = "", val saving: Boolean = false)

sealed interface SwEditUiModel {
    data object SwLoading : SwEditUiModel
    data class SwReady(val state: SwEditState) : SwEditUiModel
    data class SwError(val message: String) : SwEditUiModel
}

class SwEditPresenter(private val useCase: SwProfileUseCase, private val onBack: () -> Unit) {
    var uiModel by mutableStateOf<SwEditUiModel>(SwEditUiModel.SwLoading)
        private set
    private var started = false
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)

    fun start() {
        if (started) return
        started = true
        scope.launch { load() }
    }

    fun intent(block: SwEditIntent.() -> Unit) {
        val ready = uiModel as? SwEditUiModel.SwReady
        SwEditIntent(
            onRetry = { scope.launch { load() } },
            onBack = onBack,
            onNickname = { value -> ready?.let { uiModel = it.copy(state = it.state.copy(nickname = value)) } },
            onAbout = { value -> ready?.let { uiModel = it.copy(state = it.state.copy(about = value)) } },
            onAvatar = { path -> scope.launch { saveAvatar(path) } },
            onSave = { scope.launch { save() } },
        ).block()
    }

    private suspend fun load() {
        uiModel = SwEditUiModel.SwLoading
        uiModel = try {
            val profile = useCase.swFuncLoad()
            SwEditUiModel.SwReady(SwEditState(profile.swVarNickname, profile.swVarSign, profile.swVarAvatar))
        } catch (error: Exception) {
            SwEditUiModel.SwError(error.message ?: "Couldn't load profile")
        }
    }

    private suspend fun saveAvatar(path: String) {
        val ready = uiModel as? SwEditUiModel.SwReady ?: return
        uiModel = ready.copy(state = ready.state.copy(avatar = path, saving = true, notice = ""))
        val result = useCase.swFuncUpdateAvatar(path)
        val current = uiModel as? SwEditUiModel.SwReady ?: return
        uiModel = if (result is SwActionResult.SwFailed) current.copy(state = current.state.copy(saving = false, notice = result.swVarMessage))
        else current.copy(state = current.state.copy(saving = false, notice = "Avatar updated"))
    }

    private suspend fun save() {
        val ready = uiModel as? SwEditUiModel.SwReady ?: return
        uiModel = ready.copy(state = ready.state.copy(saving = true, notice = ""))
        val renamed = useCase.swFuncRename(ready.state.nickname.trim())
        if (renamed is SwActionResult.SwFailed) {
            uiModel = ready.copy(state = ready.state.copy(saving = false, notice = renamed.swVarMessage))
            return
        }
        val about = useCase.swFuncSaveAbout(ready.state.about.trim(), emptyList())
        uiModel = if (about is SwActionResult.SwFailed) ready.copy(state = ready.state.copy(saving = false, notice = about.swVarMessage))
        else ready.copy(state = ready.state.copy(saving = false, notice = "Saved"))
    }
}

class SwEditIntent(
    val onRetry: () -> Unit,
    val onBack: () -> Unit,
    val onNickname: (String) -> Unit,
    val onAbout: (String) -> Unit,
    val onAvatar: (String) -> Unit,
    val onSave: () -> Unit,
)

@Composable
fun EditContent(model: SwEditUiModel, intent: (SwEditIntent.() -> Unit) -> Unit) {
    val tokens = LocalTokens.current
    val context = LocalContext.current
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        uri?.let { copyToCache(context, it) }?.let { intent { onAvatar(it) } }
    }
    ScreenBackground {
        Column(Modifier.fillMaxSize()) {
            SubpageHeader("Edit Profile", onBack = { intent { onBack() } })
            when (model) {
                SwEditUiModel.SwLoading -> Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { TrackLoading() }
                is SwEditUiModel.SwError -> StatusBlock(Icons.Outlined.ErrorOutline, "Something went wrong", model.message, "Retry") { intent { onRetry() } }
                is SwEditUiModel.SwReady -> Column(Modifier.padding(tokens.spaceLarge), verticalArrangement = Arrangement.spacedBy(tokens.spaceMedium), horizontalAlignment = Alignment.CenterHorizontally) {
                    Box(Modifier.clickable { picker.launch("image/*") }) {
                        Avatar(model.state.avatar, model.state.nickname, tokens.avatarXLarge)
                    }
                    TokenText("Tap the photo to change it", tokens.cardSubtitle)
                    Field(model.state.nickname, "Nickname", { intent { onNickname(it) } })
                    Field(model.state.about, "About you", { intent { onAbout(it) } }, singleLine = false)
                    if (model.state.notice.isNotBlank()) TokenText(model.state.notice, tokens.cardSubtitle)
                    PrimaryButton(if (model.state.saving) "Saving" else "Save", enabled = !model.state.saving) { intent { onSave() } }
                }
            }
        }
    }
}

private fun copyToCache(context: Context, uri: Uri): String? = runCatching {
    val file = File(context.cacheDir, "avatar-${System.currentTimeMillis()}")
    context.contentResolver.openInputStream(uri)?.use { input -> file.outputStream().use { input.copyTo(it) } }
    file.absolutePath
}.getOrNull()

private class SwEditPreviewProvider : PreviewParameterProvider<SwEditUiModel> {
    override val values = sequenceOf(SwEditUiModel.SwReady(SwEditState("Avery", "A calm listener", "")), SwEditUiModel.SwError("Offline"))
}

@Preview
@Composable
private fun EditPreview(@PreviewParameter(SwEditPreviewProvider::class) model: SwEditUiModel) {
    androidx.compose.runtime.CompositionLocalProvider(LocalTokens provides SwTokens.whispr()) {
        EditContent(model) {}
    }
}
