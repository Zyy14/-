package com.bestie.ui.pay

import android.app.Activity
import android.content.Intent
import android.net.Uri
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
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.tooling.preview.PreviewParameter
import androidx.compose.ui.tooling.preview.PreviewParameterProvider
import com.bestie.domain.social.SwActionResult
import com.bestie.domain.social.SwPayCatalog
import com.bestie.domain.social.SwPayUseCase
import com.bestie.domain.social.SwPrivilege
import com.bestie.domain.social.SwProductOffer
import com.bestie.host.SwHostConfig
import com.bestie.ui.chrome.swFuncLabel
import com.bestie.ui.chrome.swFuncPagedBody
import com.bestie.ui.chrome.swFuncPrimaryButton
import com.bestie.ui.model.SwUiModel
import com.bestie.ui.model.swFuncIntent
import com.bestie.ui.token.SwTokens
import kotlinx.coroutines.launch

class SwPayState(
    val swVarTitle: String,
    val swVarPrivileges: List<SwPrivilege>,
    val swVarOffers: List<SwProductOffer>,
    val swVarChannels: List<String>,
    val swVarPicked: Int,
    val swVarNotice: String,
    var swVarOnBack: () -> Unit = {},
    var swVarOnPickOffer: (Int) -> Unit = {},
    var swVarOnPickChannel: (Int) -> Unit = {},
    var swVarOnBuy: () -> Unit = {},
)

class SwPayPresenter(
    private val pay: SwPayUseCase,
    private val kind: String,
    private val scenario: String,
    private val onBack: () -> Unit,
) {
    @Composable
    fun swFuncPresent(): SwUiModel<SwPayState> {
        var swVarCatalog by remember { mutableStateOf<SwPayCatalog?>(null) }
        var swVarError by remember { mutableStateOf<String?>(null) }
        var swVarOfferIndex by remember { mutableStateOf(0) }
        var swVarChannelIndex by remember { mutableStateOf(0) }
        var swVarNotice by remember { mutableStateOf("") }
        var swVarAttempt by remember { mutableIntStateOf(0) }
        val context = LocalContext.current
        val swVarScope = rememberCoroutineScope()
        LaunchedEffect(kind, swVarAttempt) {
            runCatching { pay.swFuncCatalog(kind) }
                .onSuccess { swVarCatalog = it; swVarError = null; swVarOfferIndex = it.swVarOffers.indexOfFirst { offer -> offer.swVarDefault }.coerceAtLeast(0) }
                .onFailure { swVarError = it.message ?: "Couldn't load plans"; swVarCatalog = null }
        }
        val loaded = swVarCatalog
        if (loaded == null && swVarError == null) return SwUiModel.SwLoading
        if (loaded == null) return SwUiModel.SwError(swVarError ?: "Couldn't load plans") { swVarAttempt++ }
        val title = if (kind == "FlashChat") "Flash Chat" else "${SwHostConfig.swVarDisplayName} Premium"
        val channelNames = if (loaded.swVarChannels.size <= 1) emptyList() else loaded.swVarChannels.map { it.swVarName }
        val leave = onBack
        return SwUiModel.SwReady(
            SwPayState(title, loaded.swVarPrivileges, loaded.swVarOffers, channelNames, swVarOfferIndex, swVarNotice).swFuncIntent {
                this.swVarOnBack = leave
                swVarOnPickOffer = { swVarOfferIndex = it }
                swVarOnPickChannel = { swVarChannelIndex = it }
                swVarOnBuy = {
                    val offer = loaded.swVarOffers.getOrNull(swVarOfferIndex)
                    val activity = context as? Activity
                    val channel = loaded.swVarChannels.getOrNull(swVarChannelIndex)
                    if (offer != null && activity != null) swVarScope.launch {
                        if (channel == null || channel.swVarGoogle) {
                            val result = pay.swFuncBuy(activity, offer, kind, "MyInfo", scenario)
                            swVarNotice = if (result is SwActionResult.SwFailed) result.swVarMessage else "Purchase complete"
                        } else {
                            val url = pay.swFuncWebPay(offer, kind, "MyInfo", scenario, channel.swVarId, channel.swVarCode)
                            if (url.isNullOrBlank()) swVarNotice = "Purchase unavailable"
                            else context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
                        }
                    }
                }
            },
        )
    }
}

@Composable
fun swFuncPayContent(model: SwUiModel<SwPayState>, title: String, onBack: () -> Unit, modifier: Modifier = Modifier) {
    val headline = (model as? SwUiModel.SwReady)?.swVarState?.swVarTitle ?: title
    swFuncPagedBody(headline, onBack, model, modifier) { state ->
        val flash = state.swVarTitle == "Flash Chat"
        Column(Modifier.fillMaxSize()) {
            Column(
                Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(SwTokens.spaceL),
                verticalArrangement = Arrangement.spacedBy(SwTokens.spaceL),
            ) {
                Column(
                    Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(SwTokens.radiusXl))
                        .background(SwTokens.glow)
                        .padding(SwTokens.spaceL),
                    verticalArrangement = Arrangement.spacedBy(SwTokens.spaceS),
                ) {
                    swFuncLabel(state.swVarTitle, SwTokens.titleHero)
                    swFuncLabel(
                        if (flash) "Message anyone directly. No match required." else "A membership built around who you want to meet.",
                        SwTokens.bodyMedium.copy(color = SwTokens.white),
                    )
                }
                if (state.swVarPrivileges.isNotEmpty()) {
                    swFuncLabel("Included", SwTokens.titleMedium.copy(fontWeight = FontWeight.W700))
                    state.swVarPrivileges.forEachIndexed { index, privilege ->
                        Row(
                            Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(SwTokens.radiusL))
                                .background(SwTokens.cream)
                                .padding(SwTokens.spaceM),
                            horizontalArrangement = Arrangement.spacedBy(SwTokens.spaceM),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Box(
                                Modifier.size(SwTokens.spaceXxl).clip(RoundedCornerShape(SwTokens.radiusPill)).background(SwTokens.pinkGlow.copy(alpha = 0.2f)),
                                contentAlignment = Alignment.Center,
                            ) {
                                swFuncLabel("${index + 1}", SwTokens.bodyLarge.copy(color = SwTokens.pinkLight, fontWeight = FontWeight.W700))
                            }
                            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(SwTokens.spaceXs)) {
                                swFuncLabel(privilege.swVarTitle, SwTokens.bodyLarge.copy(color = SwTokens.white, fontWeight = FontWeight.W600))
                                if (privilege.swVarRemark.isNotBlank()) swFuncLabel(privilege.swVarRemark, SwTokens.bodyMedium)
                            }
                        }
                    }
                }
                if (state.swVarOffers.isNotEmpty()) {
                    swFuncLabel("Choose a plan", SwTokens.titleMedium.copy(fontWeight = FontWeight.W700))
                    state.swVarOffers.forEachIndexed { index, offer ->
                        val picked = index == state.swVarPicked
                        Row(
                            Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(SwTokens.radiusL))
                                .background(if (picked) SwTokens.pinkGlow else SwTokens.ivory)
                                .clickable { state.swVarOnPickOffer(index) }
                                .padding(SwTokens.spaceL),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(SwTokens.spaceXs)) {
                                swFuncLabel(offer.swVarTitle, SwTokens.titleMedium.copy(fontWeight = FontWeight.W600))
                                val detail = offer.swVarDayPrice.ifBlank { offer.swVarCount }
                                if (detail.isNotBlank()) swFuncLabel(detail, SwTokens.caption.copy(color = SwTokens.white))
                            }
                            swFuncLabel(offer.swVarPrice, SwTokens.titleMedium.copy(fontWeight = FontWeight.W700))
                        }
                    }
                }
                if (state.swVarChannels.isNotEmpty()) {
                    swFuncLabel("Pay with", SwTokens.bodyMedium)
                    Row(horizontalArrangement = Arrangement.spacedBy(SwTokens.spaceS)) {
                        state.swVarChannels.forEachIndexed { index, name ->
                            Box(
                                Modifier
                                    .clip(RoundedCornerShape(SwTokens.radiusPill))
                                    .background(SwTokens.cream)
                                    .clickable { state.swVarOnPickChannel(index) }
                                    .padding(horizontal = SwTokens.spaceM, vertical = SwTokens.spaceS),
                            ) {
                                swFuncLabel(name, SwTokens.caption.copy(color = SwTokens.pinkLight))
                            }
                        }
                    }
                }
                if (state.swVarNotice.isNotEmpty()) swFuncLabel(state.swVarNotice, SwTokens.bodyMedium.copy(color = SwTokens.white))
            }
            Box(Modifier.padding(SwTokens.spaceL)) { swFuncPrimaryButton("Continue", state.swVarOnBuy) }
        }
    }
}

private class SwPayPreviewProvider : PreviewParameterProvider<SwUiModel<SwPayState>> {
    override val values = sequenceOf(
        SwUiModel.SwLoading,
        SwUiModel.SwReady(
            SwPayState(
                "Bestie Premium",
                listOf(SwPrivilege("See who likes you", "Open every like without waiting")),
                listOf(SwProductOffer("p", "t", "1 month", "$9.99", "1", "", true)),
                emptyList(),
                0,
                "",
            ),
        ),
    )
}

@Preview
@Composable
private fun swFuncPayPreview(@PreviewParameter(SwPayPreviewProvider::class) model: SwUiModel<SwPayState>) {
    val title = (model as? SwUiModel.SwReady)?.swVarState?.swVarTitle ?: "Bestie Premium"
    swFuncPayContent(model, title, onBack = {})
}
