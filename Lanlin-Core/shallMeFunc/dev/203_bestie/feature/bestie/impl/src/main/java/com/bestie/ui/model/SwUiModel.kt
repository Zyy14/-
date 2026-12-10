package com.bestie.ui.model

sealed interface SwUiModel<out T> {
    data object SwLoading : SwUiModel<Nothing>
    data class SwReady<T>(val swVarState: T) : SwUiModel<T>
    data class SwError(val swVarMessage: String, val swVarOnRetry: () -> Unit) : SwUiModel<Nothing>
}

fun <T> T.swFuncIntent(block: T.() -> Unit): T {
    block()
    return this
}
