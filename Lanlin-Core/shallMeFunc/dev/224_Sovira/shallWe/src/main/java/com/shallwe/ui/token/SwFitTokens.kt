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
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.OutlinedTextField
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
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage

object SwFitTokens {
    val swVarCanvas = Color(0xFFFFF8FB)
    val swVarSurface = Color(0xFFFFFFFF)
    val swVarPanel = Color(0xFFFFFFFF)
    val swVarCard = Color(0xFFFFFFFF)
    val swVarCardRaised = Color(0xFFF6F1FF)
    val swVarLine = Color(0x66FFD2E1)
    val swVarInk = Color(0xFF2A2230)
    val swVarMuted = Color(0xFF6E6378)
    val swVarFaint = Color(0x806E6378)
    val swVarOnAccent = Color(0xFFFFFFFF)
    val swVarViolet = Color(0xFF8E7DFF)
    val swVarPurple = Color(0xFF8E7DFF)
    val swVarPink = Color(0xFFFF5C8A)
    val swVarPinkSoft = Color(0xFFFFD2E1)
    val swVarRose = Color(0xFFFF5C8A)
    val swVarDanger = Color(0xFFFF5C8A)
    val swVarStar = Color(0xFFFF8A5B)
    val swVarDivider = Color(0x33FFD2E1)
    val swVarNav = Color(0xBFFFFFFF)
    val swVarScrim = Color(0x801A1A1A)
    val swVarMine = Color(0xFFFF5C8A)
    val swVarOnline = Color(0xFF46B88E)
    val swVarArchiveTitle = Color(0xFF2A2230)
    val swVarPhotoScrimTop = Color(0x00000000)
    val swVarPhotoScrimMid = Color(0x66000000)
    val swVarPhotoScrimBottom = Color(0xCC000000)
    val swVarGhost = Color(0xFFF6F1FF)
    val swVarGhostLine = Color(0x338E7DFF)
    val swVarGlassLine = Color(0x66FFD2E1)

    val swVarCardRadius = 20.dp
    val swVarButtonRadius = 24.dp
    val swVarNavRadius = 28.dp
    val swVarFieldRadius = 16.dp

    val swVarGradient = Brush.linearGradient(listOf(Color(0xFFFF5C8A), Color(0xFF8E7DFF)))
    val swVarBackdrop = Brush.linearGradient(listOf(Color(0xFFFFF8FB), Color(0xFFF2E6F7)))
    val swVarSoul = Brush.linearGradient(listOf(Color(0xFFFFFFFF), Color(0xFFFFF8FB)))
    val swVarHeader = Brush.linearGradient(listOf(Color(0xFFFF5C8A), Color(0xFFFFD2E1)))
    val swVarDiscoverGradients = listOf(
        listOf(Color(0xFFFF5C8A), Color(0xFF8E7DFF)),
        listOf(Color(0xFF8E7DFF), Color(0xFFFFD2E1)),
        listOf(Color(0xFFFF8A5B), Color(0xFFFF5C8A)),
        listOf(Color(0xFF46B88E), Color(0xFF8E7DFF)),
        listOf(Color(0xFFFF5C8A), Color(0xFFFFD2E1)),
        listOf(Color(0xFF8E7DFF), Color(0xFFFF8A5B)),
        listOf(Color(0xFFFFD2E1), Color(0xFF46B88E)),
        listOf(Color(0xFF8E7DFF), Color(0xFFFF5C8A)),
        listOf(Color(0xFFFF8A5B), Color(0xFF8E7DFF)),
        listOf(Color(0xFF46B88E), Color(0xFFFF5C8A)),
    )

    val swVarFont = FontFamily.SansSerif

    @Composable
    fun swFuncText(text: String, style: TextStyle) {
        Text(text = text, style = style)
    }

    @Composable
    fun swFuncTitle(text: String, size: Int = 28) {
        Text(
            text = text,
            color = swVarInk,
            fontFamily = swVarFont,
            fontWeight = FontWeight.ExtraBold,
            fontSize = size.sp,
            letterSpacing = (-0.5).sp,
        )
    }

    @Composable
    fun swFuncCompactButton(label: String, onClick: () -> Unit) {
        Box(
            modifier = Modifier
                .height(50.dp)
                .clip(RoundedCornerShape(swVarButtonRadius))
                .background(swVarRose)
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
                .height(50.dp)
                .clip(RoundedCornerShape(15.dp))
                .background(swVarCard)
                .border(1.dp, swVarGlassLine, RoundedCornerShape(15.dp))
                .clickable(onClick = onClick),
            contentAlignment = Alignment.Center,
        ) {
            swFuncText(label, TextStyle(color = swVarInk, fontFamily = swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 16.sp))
        }
    }

    @Composable
    fun swFuncButton(label: String, enabled: Boolean = true, onClick: () -> Unit) {
        Button(
            onClick = onClick,
            enabled = enabled,
            modifier = Modifier.fillMaxWidth().height(50.dp),
            shape = RoundedCornerShape(swVarButtonRadius),
            colors = ButtonDefaults.buttonColors(
                containerColor = swVarRose,
                contentColor = swVarOnAccent,
                disabledContainerColor = Color.Gray.copy(alpha = 0.3f),
                disabledContentColor = swVarInk.copy(alpha = 0.5f),
            ),
        ) {
            Text(label, fontFamily = swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 16.sp)
        }
    }

    @Composable
    fun swFuncField(value: String, hint: String, onValueChange: (String) -> Unit) {
        OutlinedTextField(
            value = value,
            onValueChange = onValueChange,
            modifier = Modifier.fillMaxWidth(),
            placeholder = { Text(hint, color = swVarFaint, fontSize = 16.sp) },
            singleLine = true,
            textStyle = TextStyle(color = swVarInk, fontFamily = swVarFont, fontSize = 16.sp),
            shape = RoundedCornerShape(swVarFieldRadius),
        )
    }

    @Composable
    fun swFuncAvatar(
        url: String,
        label: String,
        modifier: Modifier = Modifier,
        swVarCircle: Boolean = false,
        swVarRadius: Dp = 15.dp,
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

fun Modifier.swFuncGlass(radius: Dp = SwFitTokens.swVarCardRadius): Modifier {
    val shape = RoundedCornerShape(radius)
    return this
        .shadow(8.dp, shape, ambientColor = Color.Black.copy(alpha = 0.04f), spotColor = Color.Black.copy(alpha = 0.06f))
        .clip(shape)
        .background(SwFitTokens.swVarSurface)
}
