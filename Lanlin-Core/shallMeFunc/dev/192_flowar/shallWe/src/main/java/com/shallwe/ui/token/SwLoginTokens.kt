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
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

object SwLoginTokens {
    val swVarCanvas = Color(0xFF07101C)
    val swVarInk = Color(0xFFF7F7F5)
    val swVarMuted = Color(0xFFC9CDD5)
    val swVarLine = Color(0xFF2B3445)
    val swVarField = Color(0xFF121C2A)
    val swVarAccent = Color(0xFFD8C29A)
    val swVarAccentInk = Color(0xFF18130D)
    val swVarScrim = Color(0xDE000000)

    val swVarScreenPadding = 28.dp
    val swVarStackGap = 16.dp
    val swVarFieldRadius = 14.dp
    val swVarFieldHeight = 54.dp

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
        BasicTextField(
            value = value,
            onValueChange = onValueChange,
            singleLine = true,
            textStyle = TextStyle(color = swVarInk, fontFamily = SwFitTokens.swVarFont, fontSize = 16.sp),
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
        val background = if (enabled) swVarAccent else swVarLine
        val content = if (enabled) swVarAccentInk else swVarMuted
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(swVarFieldHeight)
                .clip(RoundedCornerShape(27.dp))
                .background(background)
                .then(if (enabled) Modifier.clickable(onClick = onClick) else Modifier),
            contentAlignment = Alignment.Center,
        ) {
            swFuncLabel(label, TextStyle(color = content, fontFamily = SwFitTokens.swVarFont, fontWeight = FontWeight.SemiBold, fontSize = 17.sp))
        }
    }
}
