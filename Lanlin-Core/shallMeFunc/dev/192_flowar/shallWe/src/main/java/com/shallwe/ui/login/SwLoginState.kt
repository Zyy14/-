package com.shallwe.ui.login

import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
data class SwLoginState(
    val swVarForm: SwForm = SwForm(),
    val swVarDialog: SwDialog? = null,
) : Parcelable {
    @Parcelize
    data class SwForm(
        val swVarEmail: String = "",
        val swVarPassword: String = "",
        val swVarSubmitting: Boolean = false,
    ) : Parcelable

    @Parcelize
    sealed interface SwDialog : Parcelable {
        data object SwLoading : SwDialog
        data class SwMessage(val swVarText: String) : SwDialog
        data class SwBanned(val swVarText: String) : SwDialog
    }
}
