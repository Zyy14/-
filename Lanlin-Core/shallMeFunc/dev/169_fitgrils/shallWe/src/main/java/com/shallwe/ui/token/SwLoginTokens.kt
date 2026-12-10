package com.shallwe.ui.token

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

object SwLoginTokens {
    val swVarCanvas = Color(0xFF111113)
    val swVarInk = Color(0xFFF4F1EA)
    val swVarMuted = Color(0xFF9A958C)
    val swVarLine = Color(0xFF3A3834)
    val swVarField = Color(0xFF1C1B19)
    val swVarAccent = Color(0xFFE85D4C)
    val swVarAccentInk = Color(0xFF1A0E0C)
    val swVarScrim = Color(0xCC0B0B0C)

    val swVarScreenPadding = 24.dp
    val swVarStackGap = 16.dp
    val swVarFieldRadius = 14.dp
    val swVarFieldHeight = 52.dp

    @Composable
    fun swFuncLabel(text: String, style: TextStyle = TextStyle(color = swVarInk, fontSize = 16.sp)) {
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
        BasicTextField(
            value = value,
            onValueChange = onValueChange,
            singleLine = true,
            textStyle = TextStyle(color = swVarInk, fontSize = 16.sp),
            cursorBrush = SolidColor(swVarAccent),
            visualTransformation = visualTransformation,
            keyboardOptions = KeyboardOptions(keyboardType = keyboardType, imeAction = imeAction),
            modifier = Modifier
                .fillMaxWidth()
                .height(swVarFieldHeight)
                .clip(RoundedCornerShape(swVarFieldRadius))
                .background(swVarField)
                .border(1.dp, swVarLine, RoundedCornerShape(swVarFieldRadius))
                .padding(horizontal = 16.dp),
            decorationBox = { inner ->
                Box(modifier = Modifier.fillMaxWidth(), contentAlignment = Alignment.CenterStart) {
                    if (value.isEmpty()) {
                        swFuncLabel(placeholder, TextStyle(color = swVarMuted, fontSize = 16.sp))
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
        val background = if (enabled) swVarAccent else swVarLine
        val content = if (enabled) swVarAccentInk else swVarMuted
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(swVarFieldHeight)
                .clip(RoundedCornerShape(swVarFieldRadius))
                .background(background)
                .then(if (enabled) Modifier.clickable(onClick = onClick) else Modifier),
            contentAlignment = Alignment.Center,
        ) {
            swFuncLabel(label, TextStyle(color = content, fontSize = 16.sp))
        }
    }
}
