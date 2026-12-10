package com.shallwe.ui.token

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import com.shallwe.module.R

object SwFitTokens {
    val swVarCanvas = Color(0xFF0D0D12)
    val swVarSurface = Color(0xFF1A1A24)
    val swVarCard = Color(0xFF252532)
    val swVarCardRaised = Color(0xFF2E2E3D)
    val swVarLine = Color(0xFF3A3A4A)
    val swVarInk = Color(0xFFFFFFFF)
    val swVarMuted = Color(0xFFB0B0C0)
    val swVarFaint = Color(0xFF6E6E82)
    val swVarViolet = Color(0xFF5246FF)
    val swVarPurple = Color(0xFF892DFF)
    val swVarPink = Color(0xFFF92CFF)
    val swVarNav = Color(0xFF0F0F16)
    val swVarScrim = Color(0xCC07070C)
    val swVarMine = Color(0xFF3A2468)
    val swVarOnline = Color(0xFF3DDC97)

    val swVarGradient = Brush.horizontalGradient(listOf(swVarViolet, swVarPurple, swVarPink))
    val swVarHeader = Brush.verticalGradient(
        listOf(Color(0x665246FF), Color(0x33892DFF), Color(0x14F92CFF), swVarCanvas),
    )

    val swVarFont = FontFamily(
        Font(R.font.orbitron_regular, FontWeight.Normal),
        Font(R.font.orbitron_medium, FontWeight.Medium),
        Font(R.font.orbitron_semibold, FontWeight.SemiBold),
        Font(R.font.orbitron_bold, FontWeight.Bold),
    )

    @Composable
    fun swFuncText(text: String, style: TextStyle) {
        BasicText(text = text, style = style)
    }

    @Composable
    fun swFuncTitle(text: String, size: Int = 28) {
        BasicText(
            text = text,
            style = TextStyle(
                brush = swVarGradient,
                fontFamily = swVarFont,
                fontWeight = FontWeight.Bold,
                fontSize = size.sp,
            ),
        )
    }

    @Composable
    fun swFuncCompactButton(label: String, onClick: () -> Unit) {
        Box(
            modifier = Modifier
                .height(52.dp)
                .clip(RoundedCornerShape(14.dp))
                .background(swVarGradient)
                .clickable(onClick = onClick)
                .padding(horizontal = 18.dp),
            contentAlignment = Alignment.Center,
        ) {
            swFuncText(label, TextStyle(color = swVarInk, fontFamily = swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 14.sp))
        }
    }

    @Composable
    fun swFuncSecondaryButton(label: String, onClick: () -> Unit) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(48.dp)
                .clip(RoundedCornerShape(14.dp))
                .border(1.dp, swVarLine, RoundedCornerShape(14.dp))
                .clickable(onClick = onClick),
            contentAlignment = Alignment.Center,
        ) {
            swFuncText(label, TextStyle(color = swVarMuted, fontFamily = swVarFont, fontSize = 14.sp))
        }
    }

    @Composable
    fun swFuncButton(label: String, enabled: Boolean = true, onClick: () -> Unit) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(52.dp)
                .clip(RoundedCornerShape(14.dp))
                .background(if (enabled) swVarGradient else Brush.linearGradient(listOf(swVarLine, swVarLine)))
                .then(if (enabled) Modifier.clickable(onClick = onClick) else Modifier),
            contentAlignment = Alignment.Center,
        ) {
            swFuncText(label, TextStyle(color = swVarInk, fontFamily = swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 15.sp))
        }
    }

    @Composable
    fun swFuncField(value: String, hint: String, onValueChange: (String) -> Unit) {
        BasicTextField(
            value = value,
            onValueChange = onValueChange,
            textStyle = TextStyle(color = swVarInk, fontSize = 15.sp),
            cursorBrush = SolidColor(swVarPink),
            modifier = Modifier
                .fillMaxWidth()
                .height(52.dp)
                .clip(RoundedCornerShape(12.dp))
                .background(swVarCard)
                .padding(horizontal = 16.dp, vertical = 16.dp),
            decorationBox = { inner ->
                Box {
                    if (value.isEmpty()) {
                        swFuncText(hint, TextStyle(color = swVarFaint, fontSize = 15.sp))
                    }
                    inner()
                }
            },
        )
    }

    @Composable
    fun swFuncAvatar(
        url: String,
        label: String,
        modifier: Modifier = Modifier,
        swVarCircle: Boolean = false,
        swVarRadius: Dp = 18.dp,
    ) {
        val shape = if (swVarCircle) CircleShape else RoundedCornerShape(swVarRadius)
        Box(
            modifier = modifier
                .clip(shape)
                .background(swVarHeader),
            contentAlignment = Alignment.Center,
        ) {
            if (url.isNotBlank()) {
                AsyncImage(
                    model = url,
                    contentDescription = label,
                    contentScale = ContentScale.Crop,
                    modifier = Modifier.matchParentSize(),
                )
            } else {
                swFuncText(
                    label.take(1).uppercase(),
                    TextStyle(color = swVarInk, fontFamily = swVarFont, fontWeight = FontWeight.Bold, fontSize = 28.sp),
                )
            }
        }
    }

    @Composable
    fun swFuncDot(online: Boolean) {
        Box(
            modifier = Modifier
                .size(10.dp)
                .clip(CircleShape)
                .background(if (online) swVarOnline else swVarFaint)
                .border(1.dp, swVarCanvas, CircleShape),
        )
    }
}
