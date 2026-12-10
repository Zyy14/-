package com.whispr.data.auth

import com.whispr.data.db.SwSessionStore
import com.whispr.data.im.SwImClient
import com.whispr.domain.auth.SwLoginOutcome
import com.whispr.domain.auth.SwLoginRepository
import com.whispr.net.SwNetState
import com.whispr.net.SwShallWeRepository
import com.whispr.net.ext.SwSignInType
import java.io.IOException


class SwLoginRepositoryImpl(
    private val swVarRepository: SwShallWeRepository,
    private val swVarSessionStore: SwSessionStore,
    private val swVarIm: SwImClient,
) : SwLoginRepository {
    override suspend fun swFuncLogin(email: String, password: String): SwLoginOutcome {
        val state = try {
            swVarRepository.swFuncSigIn(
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
                    swVarSessionStore.swFuncSave(
                        token = token,
                        imToken = data.swVarImToken.orEmpty(),
                        userId = data.swVarUserId ?: 0L,
                        nickname = data.swVarNickname.orEmpty(),
                        headPic = data.swVarHeadPic.orEmpty(),
                    )
                    runCatching { swVarIm.swFuncConnect() }
                    SwLoginOutcome.SwSuccess(swVarNickname = data.swVarNickname.orEmpty())
                }
            }
            is SwNetState.SwFailure -> SwLoginOutcome.SwFailure(state.swVarError.swVarCode, state.swVarError.message)
        }
    }
}
