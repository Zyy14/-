package com.shallwe.ui.token

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsFocusedAsState
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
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
    val swVarCanvas = Color(0xFF1E1D2E)
    val swVarSurface = Color(0xFF252433)
    val swVarPanel = Color(0xFF252433)
    val swVarCard = Color(0xFF252433)
    val swVarCardRaised = Color(0xFF2C2B3C)
    val swVarLine = Color(0xFF3D3B4D)
    val swVarInk = Color(0xFFE8E6F0)
    val swVarMuted = Color(0xFFB8B5C4)
    val swVarFaint = Color(0x80B8B5C4)
    val swVarOnAccent = Color(0xFFFFFFFF)
    val swVarViolet = Color(0xFF9B7EDE)
    val swVarPurple = Color(0xFFB794D4)
    val swVarPink = Color(0xFFE8B4B8)
    val swVarPinkSoft = Color(0xFFD4C5E2)
    val swVarRose = Color(0xFFFF6B9D)
    val swVarDanger = Color(0xFFFF9A9A)
    val swVarStar = Color(0xFFFFB88C)
    val swVarDivider = Color(0xFF3D3B4D)
    val swVarNav = Color(0xFF252433)
    val swVarScrim = Color(0xCC0E0D16)
    val swVarMine = Color(0xFFE8B4B8)
    val swVarOnline = Color(0xFF98D4A4)
    val swVarArchiveTitle = Color(0xFFE8E6F0)
    val swVarPhotoScrimTop = Color(0x00000000)
    val swVarPhotoScrimMid = Color(0x99000000)
    val swVarPhotoScrimBottom = Color(0xD9000000)
    val swVarGhost = Color(0xFF2C2B3C)
    val swVarGhostLine = Color(0xFF3D3B4D)
    val swVarGlassLine = Color(0x333D3B4D)
    val swVarChampagne = Color(0xFFF5E6C8)
    val swVarMint = Color(0xFF7FDBCA)
    val swVarBlush = Color(0xFFFFB6C1)
    val swVarWarning = Color(0xFFFFD699)

    val swVarCardRadius = 16.dp
    val swVarButtonRadius = 12.dp
    val swVarNavRadius = 16.dp
    val swVarFieldRadius = 12.dp
    val swVarHeroRadius = 24.dp

    val swVarGradient = Brush.linearGradient(listOf(Color(0xFFE8B4B8), Color(0xFF9B7EDE)))
    val swVarBackdrop = Brush.linearGradient(listOf(Color(0xFF1E1D2E), Color(0xFF1E1D2E)))
    val swVarSoul = Brush.linearGradient(listOf(Color(0xFFE8B4B8), Color(0xFFD4C5E2)))
    val swVarHeader = Brush.linearGradient(listOf(Color(0xFFE8B4B8), Color(0xFF9B7EDE)))
    val swVarDiscoverGradients = listOf(
        listOf(Color(0xFFE8B4B8), Color(0xFF9B7EDE)),
        listOf(Color(0xFFB794D4), Color(0xFF7FDBCA)),
        listOf(Color(0xFFFFB88C), Color(0xFFFF6B9D)),
        listOf(Color(0xFF9B7EDE), Color(0xFFE8B4B8)),
        listOf(Color(0xFFFF6B9D), Color(0xFFD4C5E2)),
        listOf(Color(0xFF7FDBCA), Color(0xFF9B7EDE)),
    )

    val swVarFont = FontFamily(
        Font(R.font.ubuntu_regular, FontWeight.Normal),
        Font(R.font.ubuntu_medium, FontWeight.Medium),
        Font(R.font.ubuntu_bold, FontWeight.Bold),
    )

    @Composable
    fun swFuncText(text: String, style: TextStyle) {
        Text(text = text, style = style.copy(fontFamily = style.fontFamily ?: swVarFont))
    }

    @Composable
    fun swFuncTitle(text: String, size: Int = 28) {
        Text(
            text = text,
            color = swVarInk,
            fontFamily = swVarFont,
            fontWeight = FontWeight.Bold,
            fontSize = size.sp,
        )
    }

    @Composable
    fun swFuncCompactButton(label: String, onClick: () -> Unit) {
        Box(
            modifier = Modifier
                .height(48.dp)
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
                .clip(RoundedCornerShape(swVarButtonRadius))
                .background(swVarCanvas)
                .border(1.dp, swVarLine, RoundedCornerShape(swVarButtonRadius))
                .clickable(onClick = onClick),
            contentAlignment = Alignment.Center,
        ) {
            swFuncText(label, TextStyle(color = swVarMuted, fontFamily = swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 15.sp))
        }
    }

    @Composable
    fun swFuncButton(label: String, enabled: Boolean = true, onClick: () -> Unit) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(52.dp)
                .clip(RoundedCornerShape(swVarButtonRadius))
                .background(if (enabled) swVarPink else swVarLine)
                .clickable(enabled = enabled, onClick = onClick),
            contentAlignment = Alignment.Center,
        ) {
            swFuncText(
                label,
                TextStyle(color = swVarOnAccent, fontFamily = swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 16.sp),
            )
        }
    }

    @Composable
    fun swFuncField(value: String, hint: String, onValueChange: (String) -> Unit) {
        val interaction = remember { MutableInteractionSource() }
        val focused by interaction.collectIsFocusedAsState()
        val shape = RoundedCornerShape(swVarFieldRadius)
        BasicTextField(
            value = value,
            onValueChange = onValueChange,
            interactionSource = interaction,
            singleLine = true,
            textStyle = TextStyle(color = swVarInk, fontFamily = swVarFont, fontSize = 16.sp),
            cursorBrush = SolidColor(swVarPink),
            modifier = Modifier
                .fillMaxWidth()
                .height(52.dp)
                .clip(shape)
                .background(swVarCanvas)
                .border(if (focused) 2.dp else 1.dp, if (focused) swVarPink else swVarLine, shape)
                .padding(horizontal = 16.dp),
            decorationBox = { inner ->
                Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.CenterStart) {
                    if (value.isEmpty()) {
                        swFuncText(hint, TextStyle(color = swVarFaint, fontFamily = swVarFont, fontSize = 16.sp))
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
        swVarRadius: Dp = 16.dp,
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
                    TextStyle(color = swVarOnAccent, fontFamily = swVarFont, fontWeight = FontWeight.Bold, fontSize = 28.sp),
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

fun Modifier.swFuncGlass(radius: Dp = SwFitTokens.swVarCardRadius): Modifier {
    val shape = RoundedCornerShape(radius)
    return this
        .shadow(8.dp, shape, ambientColor = Color.Black.copy(alpha = 0.2f), spotColor = Color.Black.copy(alpha = 0.2f))
        .clip(shape)
        .background(SwFitTokens.swVarSurface)
}
