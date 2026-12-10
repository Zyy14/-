package com.shallwe.ui.shell

import android.os.Parcelable
import androidx.compose.runtime.Composable
import androidx.compose.runtime.MutableState
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import com.shallwe.domain.social.SwOpenFrom
import com.slack.circuit.runtime.Navigator
import com.slack.circuit.runtime.screen.PopResult
import com.slack.circuit.runtime.screen.Screen
import kotlinx.collections.immutable.ImmutableList
import kotlinx.collections.immutable.toPersistentList
import kotlinx.parcelize.Parcelize

@Parcelize
sealed interface SwScreen : Screen, Parcelable {
    @Parcelize
    data object Login : SwScreen

    @Parcelize
    data object Tabs : SwScreen

    @Parcelize
    data class Detail(val userId: String, val from: SwOpenFrom) : SwScreen

    @Parcelize
    data class Chat(
        val userId: String,
        val relationId: String,
        val nickname: String,
        val avatar: String,
    ) : SwScreen

    @Parcelize
    data object Settings : SwScreen

    @Parcelize
    data object Visitors : SwScreen

    @Parcelize
    data object Edit : SwScreen

    @Parcelize
    data class Pay(val kind: String, val scenario: String, val entry: String) : SwScreen
}

@Parcelize
data class SwBackStack(val screens: List<SwScreen>) : Parcelable

class SwNavigator(
    private val stack: MutableState<SwBackStack>,
    var hostMode: Boolean,
    var onHostEnded: () -> Unit,
) : Navigator {
    override fun goTo(screen: Screen): Boolean {
        val route = screen as? SwScreen ?: return false
        stack.value = SwBackStack(stack.value.screens + route)
        return true
    }

    override fun pop(result: PopResult?): Screen? {
        val current = stack.value.screens
        if (current.size <= 1) return null
        stack.value = SwBackStack(current.dropLast(1))
        return current.last()
    }

    override fun peek(): Screen? = stack.value.screens.lastOrNull()

    override fun peekBackStack(): ImmutableList<Screen> = stack.value.screens.toPersistentList()

    override fun resetRoot(
        newRoot: Screen,
        saveState: Boolean,
        restoreState: Boolean,
    ): ImmutableList<Screen> {
        val previous = stack.value.screens.toPersistentList()
        stack.value = SwBackStack(listOf(newRoot as SwScreen))
        return previous
    }

    fun onSessionEnded() {
        if (hostMode) onHostEnded() else resetRoot(SwScreen.Login)
    }
}

@Composable
fun rememberSwNavigator(hostMode: Boolean, signedIn: Boolean, onHostEnded: () -> Unit): SwNavigator {
    val initial = if (hostMode || signedIn) SwScreen.Tabs else SwScreen.Login
    val stack = rememberSaveable { mutableStateOf(SwBackStack(listOf(initial))) }
    val navigator = remember { SwNavigator(stack, hostMode, onHostEnded) }
    navigator.hostMode = hostMode
    navigator.onHostEnded = onHostEnded
    return navigator
}
