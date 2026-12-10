package com.bestie.data.auth

import com.bestie.data.db.SwSessionStore
import com.bestie.data.im.SwImClient
import com.bestie.domain.auth.SwLoginOutcome
import com.bestie.domain.auth.SwLoginRepository
import com.bestie.net.SwNetState
import com.bestie.net.SwShallWeRepository
import com.bestie.net.ext.SwSignInType
import java.io.IOException


class SwLoginRepositoryImpl(
    private val repository: SwShallWeRepository,
    private val sessionStore: SwSessionStore,
    private val im: SwImClient,
) : SwLoginRepository {
    override suspend fun swFuncLogin(email: String, password: String): SwLoginOutcome {
        val state = try {
            repository.swFuncSigIn(
                loginType = SwSignInType.EMAIL,
                email = email,
                password = password,
            )
        } catch (_: IOException) {
            return SwLoginOutcome.SwFailure(swVarCode = null, swVarMessage = "Network unavailable")
        }
        return when (state) {
            is SwNetState.SwSuccess -> {
                val data = state.swVarData
                val token = data?.swVarSessionId
                if (token.isNullOrEmpty()) {
                    SwLoginOutcome.SwFailure(swVarCode = null, swVarMessage = "Login failed")
                } else {
                    sessionStore.swFuncSave(
                        token = token,
                        imToken = data.swVarImToken.orEmpty(),
                        userId = data.swVarUserId ?: 0L,
                        nickname = data.swVarNickname.orEmpty(),
                        headPic = data.swVarHeadPic.orEmpty(),
                    )
                    runCatching { im.swFuncConnect() }
                    SwLoginOutcome.SwSuccess(swVarNickname = data.swVarNickname.orEmpty())
                }
            }
            is SwNetState.SwFailure -> SwLoginOutcome.SwFailure(state.swVarError.swVarCode, state.swVarError.message)
        }
    }
}
