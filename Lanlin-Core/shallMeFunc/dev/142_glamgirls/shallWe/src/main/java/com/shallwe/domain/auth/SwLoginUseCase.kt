package com.shallwe.domain.auth

import com.shallwe.di.SwSingleton
import me.tatarka.inject.annotations.Inject

sealed interface SwLoginOutcome {
    data class SwSuccess(val swVarNickname: String) : SwLoginOutcome
    data class SwFailure(val swVarCode: Int?, val swVarMessage: String?) : SwLoginOutcome
}

@SwSingleton
@Inject
class SwLoginUseCase(
    private val swVarRepository: SwLoginRepository,
) {
    suspend fun swFuncExecute(email: String, password: String): SwLoginOutcome {
        return swVarRepository.swFuncLogin(email.trim(), password)
    }
}
