package com.shallwe.data.auth

import com.shallwe.data.db.SwSessionStore
import com.shallwe.data.im.SwImClient
import com.shallwe.domain.auth.SwLoginOutcome
import com.shallwe.domain.auth.SwLoginRepository
import com.shallwe.net.SwNetState
import com.shallwe.net.SwShallWeRepository
import com.shallwe.net.ext.SwSignInType
import java.io.IOException

import dev.zacsweers.metro.AppScope
import dev.zacsweers.metro.Inject
import dev.zacsweers.metro.SingleIn

@SingleIn(AppScope::class)
@Inject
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
