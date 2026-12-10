package com.shallwe.domain.auth

import dev.zacsweers.metro.AppScope
import dev.zacsweers.metro.Inject
import dev.zacsweers.metro.SingleIn

sealed interface SwLoginOutcome {
    data class SwSuccess(val swVarNickname: String) : SwLoginOutcome
    data class SwFailure(val swVarCode: Int?, val swVarMessage: String?) : SwLoginOutcome
}

@SingleIn(AppScope::class)
@Inject
class SwLoginUseCase(
    private val swVarRepository: SwLoginRepository,
) {
    suspend fun swFuncExecute(email: String, password: String): SwLoginOutcome {
        return swVarRepository.swFuncLogin(email.trim(), password)
    }
}
