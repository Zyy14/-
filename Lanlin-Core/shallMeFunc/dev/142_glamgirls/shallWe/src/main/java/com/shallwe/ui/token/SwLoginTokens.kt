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
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

object SwLoginTokens {
    val swVarCanvas = SwFitTokens.swVarCanvas
    val swVarInk = SwFitTokens.swVarInk
    val swVarMuted = SwFitTokens.swVarMuted
    val swVarLine = SwFitTokens.swVarGlassLine
    val swVarField = SwFitTokens.swVarCard
    val swVarAccent = SwFitTokens.swVarRose
    val swVarAccentInk = SwFitTokens.swVarOnAccent
    val swVarScrim = SwFitTokens.swVarScrim

    val swVarScreenPadding = 24.dp
    val swVarStackGap = 16.dp
    val swVarFieldRadius = 25.dp
    val swVarFieldHeight = 52.dp

    @Composable
    fun swFuncLabel(text: String, style: TextStyle = TextStyle(color = swVarInk, fontFamily = SwFitTokens.swVarFont, fontSize = 16.sp)) {
        BasicText(text = text, style = style)
    }

    @Composable
    fun swFuncField(
        value: String,
        onValueChange: (String) -> Unit,
        placeholder: String,
        visualTransformation: VisualTransformation = VisualTransformation.None,
        keyboardType: KeyboardType = KeyboardType.Text,
        imeAction: ImeAction = ImeAction.Next,
    ) {
        val interaction = remember { MutableInteractionSource() }
        val focused by interaction.collectIsFocusedAsState()
        val shape = RoundedCornerShape(swVarFieldRadius)
        BasicTextField(
            value = value,
            onValueChange = onValueChange,
            interactionSource = interaction,
            singleLine = true,
            textStyle = TextStyle(color = swVarInk, fontFamily = SwFitTokens.swVarFont, fontSize = 16.sp),
            cursorBrush = SolidColor(swVarAccent),
            visualTransformation = visualTransformation,
            keyboardOptions = KeyboardOptions(keyboardType = keyboardType, imeAction = imeAction),
            modifier = Modifier
                .fillMaxWidth()
                .height(swVarFieldHeight)
                .clip(shape)
                .background(swVarField)
                .border(if (focused) 2.dp else 0.dp, if (focused) swVarAccent else Color.Transparent, shape)
                .padding(horizontal = 20.dp),
            decorationBox = { inner ->
                Box(modifier = Modifier.fillMaxWidth(), contentAlignment = Alignment.CenterStart) {
                    if (value.isEmpty()) {
                        swFuncLabel(placeholder, TextStyle(color = SwFitTokens.swVarFaint, fontFamily = SwFitTokens.swVarFont, fontSize = 16.sp))
                    }
                    inner()
                }
            },
        )
    }

    @Composable
    fun swFuncPrimaryButton(
        label: String,
        enabled: Boolean,
        onClick: () -> Unit,
    ) {
        val background = if (enabled) swVarAccent else Color.Gray.copy(alpha = 0.3f)
        val content = if (enabled) swVarAccentInk else swVarInk.copy(alpha = 0.5f)
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(50.dp)
                .clip(RoundedCornerShape(25.dp))
                .background(background)
                .then(if (enabled) Modifier.clickable(onClick = onClick) else Modifier),
            contentAlignment = Alignment.Center,
        ) {
            swFuncLabel(label, TextStyle(color = content, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 16.sp))
        }
    }
}
