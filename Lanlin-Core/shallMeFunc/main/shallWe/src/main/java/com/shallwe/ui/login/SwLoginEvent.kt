package com.shallwe.ui.login

sealed interface SwLoginEvent {
    data class SwEmailChanged(val value: String) : SwLoginEvent
    data class SwPasswordChanged(val value: String) : SwLoginEvent
    data object SwSubmit : SwLoginEvent
    data object SwDismissDialog : SwLoginEvent
}
