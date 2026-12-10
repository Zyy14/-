package com.whispr.ui.token

import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

@Immutable
data class SwTokens(
    val backgroundStart: Color,
    val backgroundMid: Color,
    val backgroundEnd: Color,
    val cardBase: Color,
    val cardSurface: Color,
    val cardHighlight: Color,
    val textPrimary: Color,
    val textSecondary: Color,
    val textMuted: Color,
    val textAccent: Color,
    val moodGentle: Color,
    val moodRational: Color,
    val moodNight: Color,
    val moodCalm: Color,
    val moodWarm: Color,
    val bubbleUser: Color,
    val bubbleAi: Color,
    val border: Color,
    val shadow: Color,
    val spaceTiny: Dp,
    val spaceSmall: Dp,
    val spaceMedium: Dp,
    val spaceLarge: Dp,
    val spaceXLarge: Dp,
    val spaceXXLarge: Dp,
    val radiusSmall: Dp,
    val radiusMedium: Dp,
    val radiusLarge: Dp,
    val radiusCircle: Dp,
    val headerHeight: Dp,
    val cardImageHeight: Dp,
    val avatarSmall: Dp,
    val avatarMedium: Dp,
    val avatarLarge: Dp,
    val avatarXLarge: Dp,
    val buttonHeight: Dp,
    val iconButton: Dp,
    val inputHeight: Dp,
    val tagHeight: Dp,
) {
    val heroTitle: TextStyle
        get() = TextStyle(fontSize = 36.sp, fontWeight = FontWeight.Light, color = textPrimary, letterSpacing = 2.sp, lineHeight = 46.sp)
    val pageTitle: TextStyle
        get() = TextStyle(fontSize = 24.sp, fontWeight = FontWeight.Medium, color = textPrimary, letterSpacing = 0.5.sp)
    val characterName: TextStyle
        get() = TextStyle(fontSize = 20.sp, fontWeight = FontWeight.SemiBold, color = textPrimary, letterSpacing = 0.3.sp)
    val cardSubtitle: TextStyle
        get() = TextStyle(fontSize = 14.sp, fontWeight = FontWeight.Normal, color = textSecondary, lineHeight = 21.sp)
    val moodTag: TextStyle
        get() = TextStyle(fontSize = 12.sp, fontWeight = FontWeight.Medium, letterSpacing = 0.2.sp)
    val bubbleText: TextStyle
        get() = TextStyle(fontSize = 16.sp, fontWeight = FontWeight.Normal, color = textPrimary, lineHeight = 25.sp)
    val inputText: TextStyle
        get() = TextStyle(fontSize = 16.sp, fontWeight = FontWeight.Normal, color = textPrimary)
    val hintText: TextStyle
        get() = TextStyle(fontSize = 16.sp, fontWeight = FontWeight.Normal, color = textMuted)
    val timestamp: TextStyle
        get() = TextStyle(fontSize = 11.sp, fontWeight = FontWeight.Normal, color = textMuted)
    val buttonText: TextStyle
        get() = TextStyle(fontSize = 16.sp, fontWeight = FontWeight.SemiBold, letterSpacing = 0.5.sp, color = backgroundStart)
    val listTitle: TextStyle
        get() = TextStyle(fontSize = 16.sp, fontWeight = FontWeight.Medium, color = textPrimary)
    val listDescription: TextStyle
        get() = TextStyle(fontSize = 13.sp, fontWeight = FontWeight.Normal, color = textSecondary)

    companion object {
        fun whispr() = SwTokens(
            backgroundStart = Color(0xFF1A2634),
            backgroundMid = Color(0xFF243447),
            backgroundEnd = Color(0xFF2C3E50),
            cardBase = Color(0xFF3D5266),
            cardSurface = Color(0xFF4A6278),
            cardHighlight = Color(0xFF5B7289),
            textPrimary = Color(0xFFF5F6FA),
            textSecondary = Color(0xFFB2BEC3),
            textMuted = Color(0xFF7F8C8D),
            textAccent = Color(0xFF74B9FF),
            moodGentle = Color(0xFF81ECEC),
            moodRational = Color(0xFF74B9FF),
            moodNight = Color(0xFFA29BFE),
            moodCalm = Color(0xFF55EFC4),
            moodWarm = Color(0xFFFDCB6E),
            bubbleUser = Color(0xFF74B9FF),
            bubbleAi = Color(0xFF4A6278),
            border = Color(0xFF5D6D7E),
            shadow = Color(0x40000000),
            spaceTiny = 4.dp,
            spaceSmall = 8.dp,
            spaceMedium = 16.dp,
            spaceLarge = 24.dp,
            spaceXLarge = 32.dp,
            spaceXXLarge = 48.dp,
            radiusSmall = 8.dp,
            radiusMedium = 16.dp,
            radiusLarge = 24.dp,
            radiusCircle = 100.dp,
            headerHeight = 260.dp,
            cardImageHeight = 180.dp,
            avatarSmall = 36.dp,
            avatarMedium = 48.dp,
            avatarLarge = 64.dp,
            avatarXLarge = 80.dp,
            buttonHeight = 52.dp,
            iconButton = 48.dp,
            inputHeight = 52.dp,
            tagHeight = 28.dp,
        )
    }
}

val LocalTokens = staticCompositionLocalOf { SwTokens.whispr() }

fun moodColor(tokens: SwTokens, tag: String): Color = when (tag.lowercase()) {
    "gentle", "reflective" -> tokens.moodGentle
    "night", "wise" -> tokens.moodNight
    "rational", "steady" -> tokens.moodRational
    "calm", "safe" -> tokens.moodCalm
    "warm", "uplifting", "playful" -> tokens.moodWarm
    "light" -> tokens.textAccent
    else -> tokens.textAccent
}

fun moodChipColor(tokens: SwTokens, seed: String): Color {
    val palette = listOf(tokens.moodGentle, tokens.moodRational, tokens.moodNight, tokens.moodCalm, tokens.moodWarm)
    var hash = 0
    seed.forEach { hash = 31 * hash + it.code }
    return palette[(hash and Int.MAX_VALUE) % palette.size]
}
