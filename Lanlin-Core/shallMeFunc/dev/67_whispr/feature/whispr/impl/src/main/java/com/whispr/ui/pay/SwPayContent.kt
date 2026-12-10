package com.whispr.ui.pay

import android.app.Activity
import android.content.Context
import android.content.ContextWrapper
import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.tooling.preview.PreviewParameter
import androidx.compose.ui.tooling.preview.PreviewParameterProvider
import androidx.compose.ui.unit.dp
import com.whispr.domain.social.SwActionResult
import com.whispr.domain.social.SwPayCatalog
import com.whispr.domain.social.SwPayChannel
import com.whispr.domain.social.SwPayUseCase
import com.whispr.domain.social.SwPrivilege
import com.whispr.domain.social.SwProductOffer
import com.whispr.host.SwHostConfig
import com.whispr.net.SwNetCode
import com.whispr.net.ext.SwRechargeType
import com.whispr.ui.chrome.PrimaryButton
import com.whispr.ui.chrome.ScreenBackground
import com.whispr.ui.chrome.StatusBlock
import com.whispr.ui.chrome.SubpageHeader
import com.whispr.ui.chrome.TokenText
import com.whispr.ui.chrome.TrackLoading
import com.whispr.ui.token.LocalTokens
import com.whispr.ui.token.SwTokens
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

fun payKind(code: Int, vip: Boolean): String {
    if (code == SwNetCode.INSUFFICIENT_BALANCE || !vip) return SwRechargeType.VIP
    return when (code) {
        SwNetCode.FLASHCHAT_LIMIT -> SwRechargeType.FLC
        SwNetCode.WLM_LIMIT -> SwRechargeType.WLM
        else -> SwRechargeType.VIP
    }
}

data class SwPayState(
    val kind: String,
    val catalog: SwPayCatalog,
    val picked: String,
    val channelId: String,
    val buying: Boolean = false,
    val message: String = "",
)

sealed interface SwPayUiModel {
    data object SwLoading : SwPayUiModel
    data class SwReady(val state: SwPayState) : SwPayUiModel
    data class SwError(val message: String) : SwPayUiModel
}

class SwPayPresenter(
    private val useCase: SwPayUseCase,
    private val kind: String,
    private val scenario: String,
    private val onClose: () -> Unit,
) {
    var uiModel by mutableStateOf<SwPayUiModel>(SwPayUiModel.SwLoading)
        private set
    private var started = false
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)

    fun start() {
        if (started) return
        started = true
        scope.launch { load() }
    }

    fun intent(block: SwPayIntent.() -> Unit) {
        val ready = uiModel as? SwPayUiModel.SwReady
        SwPayIntent(
            onRetry = { scope.launch { load() } },
            onClose = onClose,
            onPick = { id -> ready?.let { uiModel = it.copy(state = it.state.copy(picked = id)) } },
            onChannel = { id -> ready?.let { uiModel = it.copy(state = it.state.copy(channelId = id)) } },
            onBuy = { activity -> scope.launch { buy(activity) } },
        ).block()
    }

    private suspend fun load() {
        uiModel = SwPayUiModel.SwLoading
        uiModel = try {
            val catalog = useCase.swFuncCatalog(kind)
            val picked = catalog.swVarOffers.firstOrNull { it.swVarDefault }?.swVarTplId ?: catalog.swVarOffers.firstOrNull()?.swVarTplId.orEmpty()
            val channel = catalog.swVarChannels.firstOrNull()?.swVarId.orEmpty()
            SwPayUiModel.SwReady(SwPayState(kind, catalog, picked, channel))
        } catch (error: Exception) {
            SwPayUiModel.SwError(error.message ?: "Couldn't load offers")
        }
    }

    private suspend fun buy(activity: Activity?) {
        val ready = uiModel as? SwPayUiModel.SwReady ?: return
        val offer = ready.state.catalog.swVarOffers.firstOrNull { it.swVarTplId == ready.state.picked } ?: return
        val channels = ready.state.catalog.swVarChannels
        if (channels.isEmpty()) {
            uiModel = ready.copy(state = ready.state.copy(message = "Payment is unavailable"))
            return
        }
        val channel = if (channels.size == 1) channels.first() else channels.firstOrNull { it.swVarId == ready.state.channelId } ?: channels.first()
        uiModel = ready.copy(state = ready.state.copy(buying = true, message = ""))
        val result = if (channel.swVarGoogle) {
            if (activity == null) SwActionResult.SwFailed("Payment is unavailable")
            else useCase.swFuncBuy(activity, offer, kind, "MyInfo", scenario)
        } else {
            val url = useCase.swFuncWebPay(offer, kind, "MyInfo", scenario, channel.swVarId, channel.swVarCode)
            if (url.isNullOrBlank()) SwActionResult.SwFailed("Payment is unavailable") else {
                activity?.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
                SwActionResult.SwOk
            }
        }
        uiModel = when (result) {
            is SwActionResult.SwFailed -> ready.copy(state = ready.state.copy(buying = false, message = result.swVarMessage))
            else -> ready.copy(state = ready.state.copy(buying = false, message = "Purchase sent"))
        }
    }
}

class SwPayIntent(
    val onRetry: () -> Unit,
    val onClose: () -> Unit,
    val onPick: (String) -> Unit,
    val onChannel: (String) -> Unit,
    val onBuy: (Activity?) -> Unit,
)

@Composable
fun PayContent(model: SwPayUiModel, intent: (SwPayIntent.() -> Unit) -> Unit) {
    val tokens = LocalTokens.current
    val context = LocalContext.current
    val title = when (model) {
        is SwPayUiModel.SwReady -> payTitle(model.state.kind)
        else -> payTitle(SwRechargeType.VIP)
    }
    ScreenBackground {
        Column(Modifier.fillMaxSize()) {
            SubpageHeader(title, { intent { onClose() } })
            when (model) {
                SwPayUiModel.SwLoading -> Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { TrackLoading() }
                is SwPayUiModel.SwError -> StatusBlock(Icons.Outlined.ErrorOutline, "Something went wrong", model.message, "Retry") { intent { onRetry() } }
                is SwPayUiModel.SwReady -> Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(tokens.spaceMedium), verticalArrangement = Arrangement.spacedBy(tokens.spaceMedium)) {
                    model.state.catalog.swVarPrivileges.forEach { privilege -> PrivilegeRow(privilege, tokens) }
                    model.state.catalog.swVarOffers.forEach { offer ->
                        val selected = offer.swVarTplId == model.state.picked
                        Row(
                            Modifier.fillMaxWidth().clip(RoundedCornerShape(tokens.radiusMedium)).background(tokens.cardSurface).border(if (selected) 2.dp else 1.dp, if (selected) tokens.textAccent else tokens.border, RoundedCornerShape(tokens.radiusMedium)).clickable { intent { onPick(offer.swVarTplId) } }.padding(tokens.spaceMedium),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Column(Modifier.weight(1f)) {
                                TokenText(offer.swVarTitle.ifBlank { offer.swVarCount }, tokens.listTitle)
                                if (offer.swVarDayPrice.isNotBlank()) TokenText("${offer.swVarDayPrice} / day", tokens.listDescription)
                            }
                            TokenText(offer.swVarPrice, tokens.listTitle.copy(color = if (selected) tokens.textAccent else tokens.textPrimary))
                        }
                    }
                    val channels = model.state.catalog.swVarChannels
                    if (channels.size > 1) {
                        Row(horizontalArrangement = Arrangement.spacedBy(tokens.spaceSmall)) {
                            channels.forEach { channel ->
                                val selected = channel.swVarId == model.state.channelId
                                Box(Modifier.clip(RoundedCornerShape(tokens.radiusCircle)).background(if (selected) tokens.textAccent.copy(alpha = 0.2f) else tokens.cardBase).clickable { intent { onChannel(channel.swVarId) } }.padding(horizontal = tokens.spaceMedium, vertical = tokens.spaceSmall)) {
                                    TokenText(channel.swVarName, tokens.moodTag.copy(color = tokens.textPrimary))
                                }
                            }
                        }
                    }
                    if (model.state.message.isNotBlank()) TokenText(model.state.message, tokens.cardSubtitle)
                    PrimaryButton(if (model.state.buying) "Please wait" else "Continue", enabled = !model.state.buying && model.state.picked.isNotBlank()) {
                        intent { onBuy(context.findActivity()) }
                    }
                }
            }
        }
    }
}

private fun payTitle(kind: String): String = when (kind) {
    SwRechargeType.FLC -> "Flash Chat"
    SwRechargeType.WLM -> "Likes"
    else -> "${SwHostConfig.swVarDisplayName} Premium"
}

@Composable
private fun PrivilegeRow(item: SwPrivilege, tokens: SwTokens) {
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(tokens.radiusMedium)).background(tokens.cardBase.copy(alpha = 0.7f)).padding(tokens.spaceMedium)) {
        TokenText(item.swVarTitle, tokens.listTitle)
        if (item.swVarRemark.isNotBlank()) TokenText(item.swVarRemark, tokens.listDescription)
    }
}

private fun Context.findActivity(): Activity? {
    var current: Context = this
    while (current is ContextWrapper) {
        if (current is Activity) return current
        current = current.baseContext
    }
    return null
}

private class SwPayPreviewProvider : PreviewParameterProvider<SwPayUiModel> {
    override val values = sequenceOf(
        SwPayUiModel.SwReady(SwPayState(SwRechargeType.VIP, SwPayCatalog(listOf(SwProductOffer("p", "t", "Month", "$9.99", "30")), listOf(SwPrivilege("See who likes you", "Open the likes that are waiting."))), "t", "")),
        SwPayUiModel.SwError("Couldn't load offers"),
    )
}

@Preview
@Composable
private fun PayPreview(@PreviewParameter(SwPayPreviewProvider::class) model: SwPayUiModel) {
    androidx.compose.runtime.CompositionLocalProvider(LocalTokens provides SwTokens.whispr()) {
        PayContent(model) {}
    }
}
