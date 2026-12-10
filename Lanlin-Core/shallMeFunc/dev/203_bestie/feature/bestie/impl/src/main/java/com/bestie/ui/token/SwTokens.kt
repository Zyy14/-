package com.bestie.ui.token

import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

object SwTokens {
    val pinkSoft = Color(0xFFFF6B9D)
    val pinkLight = Color(0xFFFF8FB3)
    val pinkGlow = Color(0xFFFF4D8A)
    val beige = Color(0xFF1A1A1A)
    val cream = Color(0xFF242424)
    val ivory = Color(0xFF2A2A2A)
    val grayMilk = Color(0xFF2E2E2E)
    val grayWarm = Color(0xFF3A3A3A)
    val grayText = Color(0xFFB0B0B0)
    val grayDark = Color(0xFF999999)
    val white = Color(0xFFFFFFFF)
    val black = Color(0xFF0D0D0D)
    val emotionHappy = Color(0xFFFFB74D)
    val emotionSad = Color(0xFF64B5F6)
    val emotionAngry = Color(0xFFE57373)
    val emotionAnxious = Color(0xFFBA68C8)
    val emotionNeutral = Color(0xFF90A4AE)
    val shadowSoft = Color(0x0F000000)
    val shadowGlow = Color(0x1AFFC9D9)
    val tabGlow = Color(0x4AFF4D8A)
    val scrim = Color(0x99000000)

    val warmth = Brush.linearGradient(listOf(Color(0xFF2A1A2E), Color(0xFF1A1A1A)))
    val glow = Brush.verticalGradient(listOf(Color(0xFFFF4D8A), Color(0xFFFF6B9D)))
    val cardShade = Brush.verticalGradient(
        0f to Color.Transparent,
        0.5f to Color.Transparent,
        1f to Color.Black.copy(alpha = 0.7f),
    )

    val font = FontFamily.SansSerif
    val hairline = 1.dp
    val stroke = 2.dp
    val elevationCard = 12.dp
    val spaceButton = 14.dp
    val iconSend = 44.dp
    val spaceXs = 4.dp
    val spaceS = 8.dp
    val spaceM = 16.dp
    val spaceL = 24.dp
    val spaceXl = 32.dp
    val spaceXxl = 48.dp
    val radiusS = 8.dp
    val radiusM = 16.dp
    val radiusL = 24.dp
    val radiusXl = 32.dp
    val radiusChip = 12.dp
    val radiusPill = 20.dp
    val icon = 24.dp
    val iconLarge = 40.dp
    val avatarList = 56.dp
    val avatarHeader = 36.dp
    val avatarBubble = 32.dp
    val avatarProfile = 110.dp
    val onlineDot = 8.dp
    val onlineBadge = 16.dp
    val tabLabel = 11.sp
    val spinner = 36.dp
    val emptyOrb = 120.dp
    val bannerRatio = 0.75f
    val thumb = 72.dp

    val titleLarge = TextStyle(fontFamily = font, fontSize = 28.sp, fontWeight = FontWeight.W600, color = white, letterSpacing = (-0.5).sp)
    val titleHero = TextStyle(fontFamily = font, fontSize = 32.sp, fontWeight = FontWeight.W700, color = white)
    val titleMedium = TextStyle(fontFamily = font, fontSize = 20.sp, fontWeight = FontWeight.W500, color = white)
    val bodyLarge = TextStyle(fontFamily = font, fontSize = 16.sp, fontWeight = FontWeight.W400, color = grayDark, lineHeight = 24.sp)
    val bodyMedium = TextStyle(fontFamily = font, fontSize = 14.sp, fontWeight = FontWeight.W400, color = grayText, lineHeight = 20.sp)
    val caption = TextStyle(fontFamily = font, fontSize = 12.sp, fontWeight = FontWeight.W400, color = grayText)
    val nickname = TextStyle(fontFamily = font, fontSize = 26.sp, fontWeight = FontWeight.W700, color = white, letterSpacing = 0.5.sp)
}
