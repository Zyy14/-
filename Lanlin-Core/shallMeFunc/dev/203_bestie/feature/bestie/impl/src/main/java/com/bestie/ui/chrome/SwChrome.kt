package com.bestie.ui.chrome

import android.content.Context
import android.net.Uri
import androidx.compose.foundation.Canvas
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.input.nestedscroll.NestedScrollConnection
import androidx.compose.ui.input.nestedscroll.NestedScrollSource
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.Velocity
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ColorFilter
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import com.bestie.ui.model.SwUiModel
import com.bestie.ui.token.SwTokens
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ArrowBackIos
import kotlinx.coroutines.isActive
import java.io.File

@Composable
fun swFuncGlyph(icon: ImageVector, tint: Color, description: String?, modifier: Modifier = Modifier) {
    Image(imageVector = icon, contentDescription = description, colorFilter = ColorFilter.tint(tint), modifier = modifier)
}

@Composable
fun swFuncLabel(text: String, style: TextStyle, align: TextAlign? = null) {
    androidx.compose.foundation.text.BasicText(
        text = text,
        style = if (align == null) style else style.copy(textAlign = align),
    )
}

@Composable
fun swFuncArcSpinner(modifier: Modifier = Modifier) {
    val swVarAngle = remember { mutableFloatStateOf(0f) }
    LaunchedEffect(Unit) {
        while (isActive) {
            withFrameNanos { frame ->
                swVarAngle.floatValue = (frame / 1_000_000f / 6f) % 360f
            }
        }
    }
    Canvas(modifier.size(SwTokens.spinner)) {
        val stroke = Stroke(width = 4.dp.toPx(), cap = StrokeCap.Round)
        drawArc(
            color = SwTokens.grayWarm,
            startAngle = 0f,
            sweepAngle = 360f,
            useCenter = false,
            style = stroke,
        )
        drawArc(
            brush = Brush.sweepGradient(listOf(SwTokens.pinkGlow, SwTokens.pinkSoft, SwTokens.pinkGlow.copy(alpha = 0.05f))),
            startAngle = swVarAngle.floatValue,
            sweepAngle = 270f,
            useCenter = false,
            style = stroke,
        )
    }
}

@Composable
fun swFuncLoadingBody() {
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        swFuncArcSpinner()
    }
}

@Composable
fun <T> swFuncModelBody(model: SwUiModel<T>, ready: @Composable (T) -> Unit) {
    when (model) {
        SwUiModel.SwLoading -> swFuncLoadingBody()
        is SwUiModel.SwError -> swFuncErrorBody(model.swVarMessage, model.swVarOnRetry)
        is SwUiModel.SwReady -> ready(model.swVarState)
    }
}

@Composable
fun <T> swFuncPagedBody(
    title: String,
    onBack: () -> Unit,
    model: SwUiModel<T>,
    modifier: Modifier = Modifier,
    trailing: (@Composable () -> Unit)? = null,
    ready: @Composable (T) -> Unit,
) {
    Column(modifier.fillMaxSize().background(SwTokens.beige)) {
        swFuncSubpageHeader(title, onBack, trailing)
        Box(Modifier.weight(1f).fillMaxWidth()) {
            when (model) {
                SwUiModel.SwLoading -> swFuncLoadingBody()
                is SwUiModel.SwError -> swFuncErrorBody(model.swVarMessage, model.swVarOnRetry)
                is SwUiModel.SwReady -> ready(model.swVarState)
            }
        }
    }
}

@Composable
private fun swFuncErrorBody(message: String, onRetry: () -> Unit) {
    Column(
        Modifier.fillMaxSize().padding(SwTokens.spaceL),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        swFuncLabel(message, SwTokens.bodyLarge.copy(color = SwTokens.white), TextAlign.Center)
        Spacer(Modifier.height(SwTokens.spaceM))
        swFuncPrimaryButton("Try again", onRetry)
    }
}

@Composable
fun swFuncPrimaryButton(text: String, onClick: () -> Unit, enabled: Boolean = true) {
    Box(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(SwTokens.radiusChip))
            .background(if (enabled) SwTokens.pinkGlow else SwTokens.grayMilk)
            .clickable(enabled = enabled, onClick = onClick)
            .padding(vertical = SwTokens.spaceM),
        contentAlignment = Alignment.Center,
    ) {
        swFuncLabel(
            text,
            SwTokens.bodyLarge.copy(
                color = if (enabled) SwTokens.white else SwTokens.grayText,
                fontWeight = FontWeight.W600,
            ),
        )
    }
}

@Composable
fun swFuncGhostButton(text: String, onClick: () -> Unit) {
    Box(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(SwTokens.radiusM))
            .border(SwTokens.hairline, SwTokens.grayWarm, RoundedCornerShape(SwTokens.radiusM))
            .clickable(onClick = onClick)
            .padding(vertical = SwTokens.spaceButton),
        contentAlignment = Alignment.Center,
    ) {
        swFuncLabel(text, SwTokens.bodyMedium.copy(color = SwTokens.grayText))
    }
}

@Composable
fun swFuncField(
    value: String,
    hint: String,
    onValue: (String) -> Unit,
    visual: VisualTransformation = VisualTransformation.None,
) {
    BasicTextField(
        value = value,
        onValueChange = onValue,
        textStyle = SwTokens.bodyLarge.copy(color = SwTokens.white),
        cursorBrush = androidx.compose.ui.graphics.SolidColor(SwTokens.pinkGlow),
        visualTransformation = visual,
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(SwTokens.radiusM))
            .background(SwTokens.grayWarm)
            .padding(SwTokens.spaceM),
        decorationBox = { inner ->
            Box {
                if (value.isEmpty()) swFuncLabel(hint, SwTokens.bodyMedium)
                inner()
            }
        },
    )
}

@Composable
fun swFuncSubpageHeader(title: String, onBack: () -> Unit, trailing: (@Composable () -> Unit)? = null) {
    Row(
        Modifier
            .fillMaxWidth()
            .background(SwTokens.cream)
            .padding(horizontal = SwTokens.spaceS, vertical = SwTokens.spaceS),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(Modifier.size(SwTokens.spaceXxl).clickable(onClick = onBack), contentAlignment = Alignment.Center) {
            swFuncGlyph(Icons.Outlined.ArrowBackIos, SwTokens.white, "Back")
        }
        swFuncLabel(title, SwTokens.titleMedium, null)
        Spacer(Modifier.weight(1f))
        trailing?.invoke()
    }
}

@Composable
fun swFuncAvatar(url: String, name: String, modifier: Modifier) {
    val letter = name.trim().firstOrNull()?.uppercase() ?: "?"
    Box(modifier.clip(CircleShape).background(SwTokens.pinkLight), contentAlignment = Alignment.Center) {
        if (url.isNotBlank()) {
            AsyncImage(
                model = url,
                contentDescription = name,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize(),
            )
        } else {
            swFuncLabel(letter, SwTokens.titleMedium)
        }
    }
}

@Composable
fun swFuncCropImage(url: String, name: String, modifier: Modifier) {
    Box(modifier.background(SwTokens.ivory), contentAlignment = Alignment.Center) {
        if (url.isNotBlank()) {
            AsyncImage(model = url, contentDescription = name, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
        } else {
            swFuncLabel(name.trim().firstOrNull()?.uppercase() ?: "?", SwTokens.titleHero)
        }
    }
}

@Composable
fun swFuncSettingRow(icon: ImageVector, title: String, subtitle: String, onClick: () -> Unit) {
    Row(
        Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick)
            .padding(SwTokens.spaceM),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(
            Modifier
                .size(40.dp)
                .clip(RoundedCornerShape(SwTokens.radiusS))
                .background(SwTokens.grayWarm),
            contentAlignment = Alignment.Center,
        ) {
            swFuncGlyph(icon, SwTokens.pinkGlow, title, Modifier.size(SwTokens.icon))
        }
        Column(Modifier.weight(1f).padding(horizontal = SwTokens.spaceM)) {
            swFuncLabel(title, SwTokens.bodyLarge.copy(color = SwTokens.white, fontWeight = FontWeight.W500))
            swFuncLabel(subtitle, SwTokens.caption)
        }
        swFuncLabel("›", SwTokens.bodyLarge.copy(color = SwTokens.grayText))
    }
}

@Composable
fun swFuncEmptyBlock(icon: ImageVector, title: String, body: String) {
    Column(
        Modifier.fillMaxSize().padding(SwTokens.spaceL),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Box(
            Modifier
                .size(SwTokens.emptyOrb)
                .shadow(SwTokens.spaceS, CircleShape, ambientColor = SwTokens.shadowGlow)
                .clip(CircleShape)
                .background(SwTokens.glow),
            contentAlignment = Alignment.Center,
        ) {
            swFuncGlyph(icon, SwTokens.white, null, Modifier.size(60.dp))
        }
        Spacer(Modifier.height(SwTokens.spaceL))
        swFuncLabel(title, SwTokens.titleMedium, TextAlign.Center)
        Spacer(Modifier.height(SwTokens.spaceS))
        swFuncLabel(body, SwTokens.bodyMedium.copy(color = SwTokens.grayDark), TextAlign.Center)
    }
}

@Composable
fun swFuncTabBar(items: List<Pair<ImageVector, String>>, selected: Int, onSelect: (Int) -> Unit) {
    Row(
        Modifier
            .fillMaxWidth()
            .shadow(12.dp, ambientColor = SwTokens.shadowSoft, spotColor = SwTokens.shadowSoft)
            .background(SwTokens.cream)
            .navigationBarsPadding()
            .padding(vertical = SwTokens.spaceS),
        horizontalArrangement = Arrangement.SpaceAround,
    ) {
        items.forEachIndexed { index, (icon, label) ->
            val on = index == selected
            Column(
                Modifier.clickable { onSelect(index) },
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                Box(
                    Modifier
                        .padding(SwTokens.spaceS)
                        .shadow(
                            elevation = if (on) 12.dp else 0.dp,
                            shape = CircleShape,
                            ambientColor = SwTokens.tabGlow,
                            spotColor = SwTokens.tabGlow,
                        ),
                    contentAlignment = Alignment.Center,
                ) {
                    swFuncGlyph(icon, if (on) SwTokens.pinkGlow else SwTokens.grayText, label, Modifier.size(SwTokens.icon))
                }
                swFuncLabel(
                    label,
                    TextStyle(
                        fontFamily = SwTokens.font,
                        fontSize = SwTokens.tabLabel,
                        fontWeight = if (on) FontWeight.W600 else FontWeight.W400,
                        color = if (on) SwTokens.pinkGlow else SwTokens.grayText,
                    ),
                )
            }
        }
    }
}

@Composable
fun swFuncScrimDialog(content: @Composable () -> Unit) {
    Box(Modifier.fillMaxSize().background(SwTokens.scrim), contentAlignment = Alignment.Center) {
        Column(
            Modifier
                .padding(SwTokens.spaceL)
                .fillMaxWidth()
                .clip(RoundedCornerShape(SwTokens.radiusL))
                .background(SwTokens.cream)
                .padding(SwTokens.spaceXl),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(SwTokens.spaceM),
        ) { content() }
    }
}

@Composable
fun Modifier.swFuncPullDown(onRefresh: () -> Unit): Modifier {
    val swVarRefresh = rememberUpdatedState(onRefresh)
    val threshold = with(LocalDensity.current) { SwTokens.spaceXxl.toPx() }
    val swVarConnection = remember(threshold) {
        object : NestedScrollConnection {
            private var pulled = 0f
            override fun onPostScroll(consumed: Offset, available: Offset, source: NestedScrollSource): Offset {
                if (source == NestedScrollSource.UserInput && available.y > 0f) pulled += available.y
                return Offset.Zero
            }

            override suspend fun onPreFling(available: Velocity): Velocity {
                if (pulled > threshold) swVarRefresh.value()
                pulled = 0f
                return Velocity.Zero
            }
        }
    }
    return nestedScroll(swVarConnection)
}

fun Context.swFuncCopyToCache(uri: Uri, suffix: String): String? {
    val dest = File(cacheDir, "bestie-${System.currentTimeMillis()}.$suffix")
    return runCatching {
        contentResolver.openInputStream(uri)?.use { input ->
            dest.outputStream().use { input.copyTo(it) }
        } ?: return null
        dest.absolutePath
    }.getOrNull()
}

