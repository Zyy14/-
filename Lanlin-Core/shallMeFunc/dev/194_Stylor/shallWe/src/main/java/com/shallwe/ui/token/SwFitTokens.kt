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
    val swVarCanvas = Color(0xFFFAF6F2)
    val swVarSurface = Color(0xFFFFFFFF)
    val swVarPanel = Color(0xFFF0E8E0)
    val swVarCard = Color(0xFFFFFFFF)
    val swVarCardRaised = Color(0xFFF0E8E0)
    val swVarLine = Color(0xFFE0D4C8)
    val swVarInk = Color(0xFF2C1810)
    val swVarMuted = Color(0xFF7A5544)
    val swVarFaint = Color(0xFF8B7E74)
    val swVarOnAccent = Color(0xFFFAF6F2)
    val swVarViolet = Color(0xFF8BAF8A)
    val swVarPurple = Color(0xFFC9956A)
    val swVarPink = Color(0xFF5C3D2E)
    val swVarPinkSoft = Color(0xFFE0D4C8)
    val swVarRose = Color(0xFFC9956A)
    val swVarDanger = Color(0xFFB5391B)
    val swVarStar = Color(0xFFFBBF24)
    val swVarDivider = Color(0xFFE0D4C8)
    val swVarNav = Color(0xFFF0E8E0)
    val swVarScrim = Color(0xCC2C1810)
    val swVarMine = Color(0xFF4A2E19)
    val swVarOnline = Color(0xFF52C41A)
    val swVarArchiveTitle = Color(0xFF2C1810)
    val swVarPhotoScrimTop = Color(0x00000000)
    val swVarPhotoScrimMid = Color(0x66000000)
    val swVarPhotoScrimBottom = Color(0xCC2C1810)
    val swVarGhost = Color(0xFFFFFFFF)
    val swVarGhostLine = Color(0xFFE0D4C8)
    val swVarGlassLine = Color(0xFFE0D4C8)
    val swVarChampagne = Color(0xFFC9956A)
    val swVarMint = Color(0xFF8BAF8A)
    val swVarBlush = Color(0xFFC9956A)
    val swVarWarning = Color(0xFFF59E0B)

    val swVarHomeTop = Color(0xFFFFFFFF)
    val swVarHomeBottom = Color(0xFF5C3D2E)
    val swVarCta = Color(0xFF2C1810)
    val swVarChatPage = Color(0xFFFDFBF7)
    val swVarBubbleOther = Color(0xFFF5EFEB)
    val swVarChatInk = Color(0xFF4A2E19)
    val swVarChatMuted = Color(0xFF8B7E74)
    val swVarInputLine = Color(0xFFD9D9D9)
    val swVarProfilePage = Color(0xFFFFF8F0)
    val swVarProfileInk = Color(0xFF1F2937)
    val swVarProfileMuted = Color(0xFF6B7280)
    val swVarProfileLine = Color(0xFFE5E7EB)
    val swVarSuccess = Color(0xFF10B981)

    val swVarCardRadius = 16.dp
    val swVarButtonRadius = 12.dp
    val swVarNavRadius = 16.dp
    val swVarFieldRadius = 12.dp
    val swVarHeroRadius = 28.dp

    val swVarGradient = Brush.linearGradient(listOf(Color(0xFF5C3D2E), Color(0xFFC9956A)))
    val swVarBackdrop = Brush.linearGradient(listOf(Color(0xFFFAF6F2), Color(0xFFFAF6F2)))
    val swVarSoul = Brush.linearGradient(listOf(Color(0xFFF0E8E0), Color(0xFFFFFFFF)))
    val swVarHeader = Brush.linearGradient(listOf(Color(0xFF5C3D2E), Color(0xFF8BAF8A)))
    val swVarDiscoverGradients = listOf(
        listOf(Color(0xFF5C3D2E), Color(0xFFC9956A)),
        listOf(Color(0xFF8BAF8A), Color(0xFFC9956A)),
        listOf(Color(0xFF2C1810), Color(0xFF5C3D2E)),
        listOf(Color(0xFFC9956A), Color(0xFF8BAF8A)),
        listOf(Color(0xFF5C3D2E), Color(0xFF2C1810)),
        listOf(Color(0xFF8BAF8A), Color(0xFF5C3D2E)),
    )

    val swVarFont = FontFamily(
        Font(R.font.playpen_sans_regular, FontWeight.Normal),
        Font(R.font.playpen_sans_medium, FontWeight.Medium),
        Font(R.font.playpen_sans_semibold, FontWeight.SemiBold),
        Font(R.font.playpen_sans_bold, FontWeight.Bold),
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
                .background(swVarSurface)
                .border(if (focused) 2.dp else 1.dp, if (focused) swVarChatInk else swVarInputLine, shape)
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
                .background(swVarPanel),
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
                    TextStyle(color = swVarPink, fontFamily = swVarFont, fontWeight = FontWeight.Bold, fontSize = 28.sp),
                )
            }
        }
    }

    @Composable
    fun swFuncDot(online: Boolean) {
        Box(
            modifier = Modifier
                .size(6.dp)
                .clip(CircleShape)
                .background(if (online) swVarOnline else swVarFaint),
        )
    }
}

fun Modifier.swFuncGlass(radius: Dp = SwFitTokens.swVarCardRadius): Modifier {
    val shape = RoundedCornerShape(radius)
    return this
        .shadow(0.dp, shape)
        .clip(shape)
        .background(SwFitTokens.swVarSurface)
        .border(1.dp, SwFitTokens.swVarLine, shape)
}
