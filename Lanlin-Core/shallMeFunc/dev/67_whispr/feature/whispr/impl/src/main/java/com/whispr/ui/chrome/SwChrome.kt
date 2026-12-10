package com.whispr.ui.chrome

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import coil.compose.SubcomposeAsyncImage
import com.whispr.ui.token.LocalTokens
import com.whispr.ui.token.SwTokens
import kotlinx.coroutines.isActive
import androidx.compose.runtime.withFrameNanos

@Composable
fun ScreenBackground(modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    val tokens = LocalTokens.current
    Box(
        modifier
            .fillMaxSize()
            .background(
                Brush.verticalGradient(
                    listOf(tokens.backgroundStart, tokens.backgroundMid, tokens.backgroundEnd),
                ),
            ),
    ) {
        content()
    }
}

@Composable
fun TokenText(text: String, style: TextStyle, maxLines: Int = Int.MAX_VALUE, align: TextAlign? = null) {
    BasicText(text = text, style = if (align == null) style else style.copy(textAlign = align), maxLines = maxLines, overflow = TextOverflow.Ellipsis)
}

@Composable
fun PrimaryButton(label: String, enabled: Boolean = true, onClick: () -> Unit) {
    val tokens = LocalTokens.current
    Box(
        Modifier
            .fillMaxWidth()
            .height(tokens.buttonHeight)
            .clip(RoundedCornerShape(tokens.radiusLarge))
            .background(if (enabled) tokens.moodCalm else tokens.cardSurface)
            .clickable(enabled = enabled, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        TokenText(label, tokens.buttonText.copy(color = Color.White))
    }
}

@Composable
fun Field(value: String, hint: String, onValue: (String) -> Unit, password: Boolean = false, singleLine: Boolean = true) {
    val tokens = LocalTokens.current
    val shape = RoundedCornerShape(10.dp)
    BasicTextField(
        value = value,
        onValueChange = onValue,
        singleLine = singleLine,
        textStyle = tokens.inputText,
        cursorBrush = SolidColor(tokens.textAccent),
        visualTransformation = if (password) androidx.compose.ui.text.input.PasswordVisualTransformation() else androidx.compose.ui.text.input.VisualTransformation.None,
        modifier = Modifier
            .fillMaxWidth()
            .height(if (singleLine) tokens.inputHeight else 140.dp)
            .clip(shape)
            .background(tokens.cardBase.copy(alpha = 0.85f))
            .border(1.dp, tokens.border.copy(alpha = 0.35f), shape)
            .padding(horizontal = tokens.spaceMedium, vertical = tokens.spaceSmall),
        decorationBox = { inner ->
            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.TopStart) {
                if (value.isEmpty()) TokenText(hint, tokens.hintText)
                inner()
            }
        },
    )
}

@Composable
fun TrackLoading(modifier: Modifier = Modifier) {
    val tokens = LocalTokens.current
    val sweep = remember { mutableFloatStateOf(0f) }
    LaunchedEffect(Unit) {
        var last = 0L
        while (isActive) {
            withFrameNanos { frame ->
                if (last != 0L) {
                    val delta = (frame - last) / 1_000_000_000f
                    sweep.floatValue = (sweep.floatValue + delta * 220f) % 360f
                }
                last = frame
            }
        }
    }
    Canvas(modifier.size(48.dp)) {
        val stroke = Stroke(width = 5.dp.toPx(), cap = StrokeCap.Round)
        drawArc(
            color = tokens.border.copy(alpha = 0.35f),
            startAngle = 0f,
            sweepAngle = 360f,
            useCenter = false,
            style = stroke,
            size = Size(size.minDimension, size.minDimension),
        )
        drawArc(
            brush = Brush.sweepGradient(listOf(tokens.textAccent.copy(alpha = 0.05f), tokens.textAccent)),
            startAngle = sweep.floatValue,
            sweepAngle = 270f,
            useCenter = false,
            style = stroke,
            size = Size(size.minDimension, size.minDimension),
        )
    }
}

@Composable
fun StatusBlock(icon: ImageVector, title: String, body: String, action: String? = null, onAction: (() -> Unit)? = null) {
    val tokens = LocalTokens.current
    Column(
        Modifier.fillMaxSize().padding(tokens.spaceMedium),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = androidx.compose.foundation.layout.Arrangement.Center,
    ) {
        Image(icon, contentDescription = null, modifier = Modifier.size(64.dp), colorFilter = androidx.compose.ui.graphics.ColorFilter.tint(tokens.textMuted))
        Box(Modifier.height(tokens.spaceMedium))
        TokenText(title, tokens.pageTitle.copy(color = tokens.textSecondary), align = TextAlign.Center)
        Box(Modifier.height(tokens.spaceSmall))
        TokenText(body, tokens.cardSubtitle, align = TextAlign.Center)
        if (action != null && onAction != null) {
            Box(Modifier.height(tokens.spaceLarge))
            PrimaryButton(action, onClick = onAction)
        }
    }
}

@Composable
fun SubpageHeader(title: String, onBack: () -> Unit, trailing: (@Composable () -> Unit)? = null) {
    val tokens = LocalTokens.current
    Row(
        Modifier
            .fillMaxWidth()
            .background(tokens.backgroundStart.copy(alpha = 0.9f))
            .border(width = 0.dp, color = Color.Transparent)
            .padding(horizontal = tokens.spaceSmall, vertical = tokens.spaceSmall),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(Modifier.size(tokens.iconButton).clickable(onClick = onBack), contentAlignment = Alignment.Center) {
            Canvas(Modifier.size(20.dp)) {
                drawLine(tokens.textPrimary, Offset(size.width * 0.7f, size.height * 0.15f), Offset(size.width * 0.25f, size.height * 0.5f), strokeWidth = 2.dp.toPx(), cap = StrokeCap.Round)
                drawLine(tokens.textPrimary, Offset(size.width * 0.25f, size.height * 0.5f), Offset(size.width * 0.7f, size.height * 0.85f), strokeWidth = 2.dp.toPx(), cap = StrokeCap.Round)
            }
        }
        Box(Modifier.weight(1f)) { TokenText(title, tokens.pageTitle, maxLines = 1) }
        if (trailing != null) trailing()
    }
}

@Composable
fun CropImage(url: String, modifier: Modifier, fallback: String) {
    if (url.isBlank()) {
        LetterPlate(modifier, fallback)
    } else {
        SubcomposeAsyncImage(
            model = url,
            contentDescription = null,
            modifier = modifier,
            contentScale = ContentScale.Crop,
            loading = { LetterPlate(Modifier.fillMaxSize(), fallback) },
            error = { LetterPlate(Modifier.fillMaxSize(), fallback) },
        )
    }
}

@Composable
private fun LetterPlate(modifier: Modifier, fallback: String) {
    val tokens = LocalTokens.current
    Box(modifier.background(tokens.cardHighlight), contentAlignment = Alignment.Center) {
        TokenText(fallback.take(1).uppercase(), tokens.characterName)
    }
}

@Composable
fun Avatar(url: String, label: String, size: androidx.compose.ui.unit.Dp) {
    CropImage(url, Modifier.size(size).clip(CircleShape), label)
}

@Composable
fun SectionCard(title: String, content: @Composable () -> Unit) {
    val tokens = LocalTokens.current
    Column(Modifier.fillMaxWidth().padding(horizontal = tokens.spaceMedium, vertical = tokens.spaceSmall)) {
        Box(Modifier.padding(start = tokens.spaceSmall, bottom = tokens.spaceSmall)) {
            TokenText(title, tokens.listDescription.copy(color = tokens.textMuted))
        }
        Column(
            Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(tokens.radiusMedium))
                .background(tokens.cardBase.copy(alpha = 0.5f)),
        ) {
            content()
        }
    }
}

@Composable
fun SettingRow(icon: ImageVector, title: String, trailing: String? = null, onClick: (() -> Unit)? = null) {
    val tokens = LocalTokens.current
    Row(
        Modifier
            .fillMaxWidth()
            .clickable(enabled = onClick != null, onClick = { onClick?.invoke() })
            .padding(horizontal = tokens.spaceMedium, vertical = tokens.spaceSmall + 4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Image(icon, contentDescription = null, modifier = Modifier.size(22.dp), colorFilter = androidx.compose.ui.graphics.ColorFilter.tint(tokens.textSecondary))
        Box(Modifier.size(tokens.spaceSmall + 4.dp))
        Box(Modifier.weight(1f)) { TokenText(title, tokens.listTitle) }
        if (trailing != null) TokenText(trailing, tokens.listDescription)
        if (trailing == null && onClick != null) {
            Canvas(Modifier.size(18.dp)) {
                drawLine(tokens.textMuted, Offset(size.width * 0.3f, size.height * 0.2f), Offset(size.width * 0.7f, size.height * 0.5f), 2.dp.toPx(), StrokeCap.Round)
                drawLine(tokens.textMuted, Offset(size.width * 0.7f, size.height * 0.5f), Offset(size.width * 0.3f, size.height * 0.8f), 2.dp.toPx(), StrokeCap.Round)
            }
        }
    }
}

@Composable
fun CardSurface(modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    val tokens = LocalTokens.current
    Column(
        modifier
            .shadow(8.dp, RoundedCornerShape(tokens.radiusMedium), ambientColor = tokens.shadow, spotColor = tokens.shadow)
            .clip(RoundedCornerShape(tokens.radiusMedium))
            .background(tokens.cardBase.copy(alpha = 0.85f))
            .padding(tokens.spaceMedium),
    ) { content() }
}

fun Modifier.screenFill(): Modifier = this.fillMaxSize()
