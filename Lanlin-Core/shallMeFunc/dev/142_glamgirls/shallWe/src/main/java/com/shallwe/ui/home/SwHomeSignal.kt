package com.shallwe.ui.home

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.setValue
import com.shallwe.domain.social.SwPersonCard

internal object SwHomeSignal {
    var ticket by mutableIntStateOf(0)
        private set
    var pending: Pair<SwPersonCard, Boolean>? = null
        private set

    fun post(card: SwPersonCard, like: Boolean) {
        pending = card to like
        ticket += 1
    }

    fun take(): Pair<SwPersonCard, Boolean>? {
        val value = pending
        pending = null
        return value
    }
}
