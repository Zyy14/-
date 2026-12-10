package com.whispr.domain.auth


sealed interface SwLoginOutcome {
    data class SwSuccess(val swVarNickname: String) : SwLoginOutcome
    data class SwFailure(val swVarCode: Int?, val swVarMessage: String?) : SwLoginOutcome
}

class SwLoginUseCase(
    private val swVarRepository: SwLoginRepository,
) {
    suspend fun swFuncExecute(email: String, password: String): SwLoginOutcome {
        return swVarRepository.swFuncLogin(email.trim(), password)
    }
}
