package com.whispr.domain.auth

interface SwLoginRepository {
    suspend fun swFuncLogin(email: String, password: String): SwLoginOutcome
}
