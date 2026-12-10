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
    val swVarCanvas = Color(0xFF07101C)
    val swVarSurface = Color(0xFF0D1623)
    val swVarCard = Color(0xFF0D1623)
    val swVarCardRaised = Color(0xFF121C2A)
    val swVarLine = Color(0xFF2B3445)
    val swVarInk = Color(0xFFF7F7F5)
    val swVarMuted = Color(0xFFC9CDD5)
    val swVarFaint = Color(0xFF8E96A3)
    val swVarOnAccent = Color(0xFF18130D)
    val swVarViolet = Color(0xFFD8C29A)
    val swVarPurple = Color(0xFFC5AA79)
    val swVarPink = Color(0xFFD8C29A)
    val swVarDanger = Color(0xFFC7686E)
    val swVarStar = Color(0xFFF3C55B)
    val swVarDivider = Color(0xFF202938)
    val swVarNav = Color(0xFF121C2A)
    val swVarScrim = Color(0xDE000000)
    val swVarMine = Color(0xFF243044)
    val swVarOnline = Color(0xFF7D9A6A)
    val swVarArchiveTitle = Color(0xFF2B2418)
    val swVarPhotoScrimTop = Color(0x26000000)
    val swVarPhotoScrimMid = Color(0x4D000000)
    val swVarPhotoScrimBottom = Color(0xE0000000)
    val swVarGhost = Color(0x33FFFFFF)
    val swVarGhostLine = Color(0x80FFFFFF)

    val swVarCardRadius = 16.dp
    val swVarButtonRadius = 27.dp
    val swVarNavRadius = 28.dp

    val swVarGradient = Brush.horizontalGradient(listOf(Color(0xFFC5AA79), Color(0xFFD8C29A), Color(0xFFF3C55B)))
    val swVarHeader = Brush.verticalGradient(
        listOf(Color(0x33D8C29A), Color(0x1407101C), swVarCanvas),
    )

    val swVarFont = FontFamily(
        Font(R.font.playpen_sans_regular, FontWeight.Normal),
        Font(R.font.playpen_sans_medium, FontWeight.Medium),
        Font(R.font.playpen_sans_semibold, FontWeight.SemiBold),
        Font(R.font.playpen_sans_bold, FontWeight.Bold),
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
                color = swVarInk,
                fontFamily = swVarFont,
                fontWeight = FontWeight.Bold,
                fontSize = size.sp,
                letterSpacing = (-0.5).sp,
            ),
        )
    }

    @Composable
    fun swFuncCompactButton(label: String, onClick: () -> Unit) {
        Box(
            modifier = Modifier
                .height(52.dp)
                .clip(RoundedCornerShape(swVarButtonRadius))
                .background(swVarPink)
                .clickable(onClick = onClick)
                .padding(horizontal = 18.dp),
            contentAlignment = Alignment.Center,
        ) {
            swFuncText(label, TextStyle(color = swVarOnAccent, fontFamily = swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 14.sp))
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
                .height(54.dp)
                .clip(RoundedCornerShape(swVarButtonRadius))
                .background(if (enabled) swVarPink else swVarLine)
                .then(if (enabled) Modifier.clickable(onClick = onClick) else Modifier),
            contentAlignment = Alignment.Center,
        ) {
            swFuncText(
                label,
                TextStyle(
                    color = if (enabled) swVarOnAccent else swVarFaint,
                    fontFamily = swVarFont,
                    fontWeight = FontWeight.SemiBold,
                    fontSize = 17.sp,
                ),
            )
        }
    }

    @Composable
    fun swFuncField(value: String, hint: String, onValueChange: (String) -> Unit) {
        BasicTextField(
            value = value,
            onValueChange = onValueChange,
            textStyle = TextStyle(color = swVarInk, fontFamily = swVarFont, fontSize = 15.sp),
            cursorBrush = SolidColor(swVarPink),
            modifier = Modifier
                .fillMaxWidth()
                .height(52.dp)
                .clip(RoundedCornerShape(14.dp))
                .background(swVarCardRaised)
                .border(1.dp, swVarLine, RoundedCornerShape(14.dp))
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
