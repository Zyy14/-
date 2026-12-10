package com.shallwe.ui.token

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.withFrameNanos
import kotlinx.coroutines.isActive
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.input.nestedscroll.NestedScrollConnection
import androidx.compose.ui.input.nestedscroll.NestedScrollSource
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.Velocity
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.foundation.Canvas
import kotlin.math.min

@Composable
fun swFuncLoading(label: String = "") {
    val angle = swFuncSpinAngle()
    Column(
        modifier = Modifier.fillMaxSize(),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(12.dp, Alignment.CenterVertically),
    ) {
        swFuncSpinner(angle, 42)
        if (label.isNotBlank()) {
            SwFitTokens.swFuncText(
                label,
                TextStyle(color = SwFitTokens.swVarMuted, fontFamily = SwFitTokens.swVarFont, fontSize = 13.sp),
            )
        }
    }
}

@Composable
fun swFuncPageHeader(title: String, onBack: () -> Unit) {
    Row(
        Modifier
            .fillMaxWidth()
            .background(SwFitTokens.swVarCanvas)
            .drawBehind {
                drawLine(
                    color = SwFitTokens.swVarDivider,
                    start = Offset(0f, size.height),
                    end = Offset(size.width, size.height),
                    strokeWidth = 1.dp.toPx(),
                )
            }
            .padding(start = 8.dp, top = 4.dp, end = 8.dp, bottom = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(Modifier.size(32.dp).clickable(onClick = onBack), contentAlignment = Alignment.Center) {
            swFuncHeaderChevron()
        }
        Box(Modifier.weight(1f).height(32.dp), contentAlignment = Alignment.Center) {
            SwFitTokens.swFuncText(
                title,
                TextStyle(
                    color = SwFitTokens.swVarInk,
                    fontFamily = SwFitTokens.swVarFont,
                    fontWeight = FontWeight.SemiBold,
                    fontSize = 18.sp,
                ),
            )
        }
        Spacer(Modifier.width(32.dp))
    }
}

@Composable
private fun swFuncHeaderChevron() {
    Canvas(Modifier.size(18.dp)) {
        val stroke = Stroke(width = 2.2.dp.toPx(), cap = StrokeCap.Round, join = androidx.compose.ui.graphics.StrokeJoin.Round)
        val path = Path().apply {
            moveTo(size.width * 0.68f, size.height * 0.16f)
            lineTo(size.width * 0.30f, size.height * 0.50f)
            lineTo(size.width * 0.68f, size.height * 0.84f)
        }
        drawPath(path, color = SwFitTokens.swVarInk, style = stroke)
    }
}

@Composable
fun swFuncBackButton(onClick: () -> Unit) {
    Box(
        modifier = Modifier.size(44.dp).clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        swFuncHeaderChevron()
    }
}

@Composable
fun swFuncCloseButton(onClick: () -> Unit) {
    Box(
        modifier = Modifier
            .size(40.dp)
            .clip(CircleShape)
            .background(SwFitTokens.swVarCard)
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        Canvas(Modifier.size(16.dp)) {
            val stroke = Stroke(width = 2.dp.toPx(), cap = StrokeCap.Round)
            drawLine(SwFitTokens.swVarInk, Offset(size.width * 0.28f, size.height * 0.28f), Offset(size.width * 0.72f, size.height * 0.72f), stroke.width, cap = StrokeCap.Round)
            drawLine(SwFitTokens.swVarInk, Offset(size.width * 0.72f, size.height * 0.28f), Offset(size.width * 0.28f, size.height * 0.72f), stroke.width, cap = StrokeCap.Round)
        }
    }
}

@Composable
fun swFuncReportButton(onClick: () -> Unit) {
    Box(
        modifier = Modifier
            .size(40.dp)
            .clip(CircleShape)
            .background(SwFitTokens.swVarCard)
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        Canvas(Modifier.size(18.dp)) {
            val radius = size.minDimension * 0.12f
            val y = size.height * 0.5f
            listOf(0.22f, 0.5f, 0.78f).forEach { fraction ->
                drawCircle(SwFitTokens.swVarInk, radius, Offset(size.width * fraction, y))
            }
        }
    }
}

@Composable
fun swFuncChevron() {
    Canvas(Modifier.size(16.dp)) {
        val stroke = Stroke(width = 1.8.dp.toPx(), cap = StrokeCap.Round, join = androidx.compose.ui.graphics.StrokeJoin.Round)
        val path = Path().apply {
            moveTo(size.width * 0.34f, size.height * 0.16f)
            lineTo(size.width * 0.68f, size.height * 0.50f)
            lineTo(size.width * 0.34f, size.height * 0.84f)
        }
        drawPath(path, color = SwFitTokens.swVarFaint, style = stroke)
    }
}

@Composable
fun swFuncSearchButton(open: Boolean, onClick: () -> Unit) {
    Box(
        modifier = Modifier
            .size(40.dp)
            .clip(CircleShape)
            .background(if (open) SwFitTokens.swVarCardRaised else SwFitTokens.swVarCard)
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        Canvas(Modifier.size(18.dp)) {
            val color = if (open) SwFitTokens.swVarPink else SwFitTokens.swVarInk
            val stroke = Stroke(width = 1.8.dp.toPx(), cap = StrokeCap.Round)
            if (open) {
                drawLine(color, Offset(size.width * 0.28f, size.height * 0.28f), Offset(size.width * 0.72f, size.height * 0.72f), strokeWidth = stroke.width, cap = StrokeCap.Round)
                drawLine(color, Offset(size.width * 0.72f, size.height * 0.28f), Offset(size.width * 0.28f, size.height * 0.72f), strokeWidth = stroke.width, cap = StrokeCap.Round)
            } else {
                drawCircle(color = color, radius = size.minDimension * 0.28f, center = Offset(size.width * 0.42f, size.height * 0.42f), style = stroke)
                drawLine(color, Offset(size.width * 0.64f, size.height * 0.64f), Offset(size.width * 0.84f, size.height * 0.84f), strokeWidth = stroke.width, cap = StrokeCap.Round)
            }
        }
    }
}

@Composable
fun swFuncPullRefresh(
    refreshing: Boolean,
    onRefresh: () -> Unit,
    modifier: Modifier = Modifier,
    content: @Composable () -> Unit,
) {
    val density = LocalDensity.current
    val threshold = with(density) { 72.dp.toPx() }
    val pull = remember { mutableFloatStateOf(0f) }
    val refreshingState = rememberUpdatedState(refreshing)
    val onRefreshState = rememberUpdatedState(onRefresh)
    LaunchedEffect(refreshing) {
        if (!refreshing) pull.floatValue = 0f
    }
    val connection = remember {
        object : NestedScrollConnection {
            override fun onPreScroll(available: Offset, source: NestedScrollSource): Offset {
                if (source != NestedScrollSource.UserInput || refreshingState.value || available.y >= 0f || pull.floatValue <= 0f) {
                    return Offset.Zero
                }
                val consumed = min(pull.floatValue, -available.y)
                pull.floatValue -= consumed
                return Offset(0f, -consumed)
            }

            override fun onPostScroll(consumed: Offset, available: Offset, source: NestedScrollSource): Offset {
                if (source != NestedScrollSource.UserInput || refreshingState.value || available.y <= 0f) {
                    return Offset.Zero
                }
                pull.floatValue = (pull.floatValue + available.y * 0.45f).coerceAtMost(threshold * 1.5f)
                return Offset(0f, available.y)
            }

            override suspend fun onPreFling(available: Velocity): Velocity {
                if (!refreshingState.value && pull.floatValue >= threshold) {
                    onRefreshState.value.invoke()
                } else if (!refreshingState.value) {
                    pull.floatValue = 0f
                }
                return Velocity.Zero
            }
        }
    }
    val shown = if (refreshing) threshold else pull.floatValue
    val angle = swFuncSpinAngle()
    Box(modifier.nestedScroll(connection)) {
        Box(Modifier.offset { IntOffset(0, shown.toInt()) }) {
            content()
        }
        if (shown > 12f) {
            Box(Modifier.align(Alignment.TopCenter).padding(top = 8.dp).size(28.dp)) {
                swFuncSpinner(if (refreshing) angle else (shown / threshold) * 270f, 28)
            }
        }
    }
}

@Composable
private fun swFuncSpinAngle(): Float {
    val angle = remember { mutableFloatStateOf(0f) }
    LaunchedEffect(Unit) {
        var last = 0L
        while (isActive) {
            withFrameNanos { frame ->
                if (last != 0L) {
                    val delta = (frame - last) / 1_000_000f
                    angle.floatValue = (angle.floatValue + delta / 900f * 360f) % 360f
                }
                last = frame
            }
        }
    }
    return angle.floatValue
}

@Composable
private fun swFuncSpinner(angle: Float, sizeDp: Int) {
    Canvas(Modifier.size(sizeDp.dp)) {
        val stroke = Stroke(width = 3.dp.toPx(), cap = StrokeCap.Round)
        drawArc(
            color = SwFitTokens.swVarLine,
            startAngle = 0f,
            sweepAngle = 360f,
            useCenter = false,
            style = stroke,
        )
        rotate(angle) {
            drawArc(
                brush = SwFitTokens.swVarGradient,
                startAngle = -90f,
                sweepAngle = 270f,
                useCenter = false,
                style = stroke,
            )
        }
    }
}
