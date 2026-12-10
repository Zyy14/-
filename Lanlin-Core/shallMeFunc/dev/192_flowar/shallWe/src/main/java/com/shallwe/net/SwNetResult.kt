package com.shallwe.net

import com.shallwe.data.db.SwSessionStore
import com.shallwe.net.model.SwBaseBean
import retrofit2.Response

fun <T> Response<SwBaseBean<T>>.toNetState(session: SwSessionStore): SwNetState<T?> {
    val body = body()
    if (isSuccessful && body?.swFuncIsSuccess() == true) {
        return SwNetState.SwSuccess(body.swVarData)
    }
    if (body?.swVarCode == SwNetCode.TOKEN_INCORRECT) {
        session.swFuncClear()
    }
    return SwNetState.SwFailure(SwNetException(body?.swVarCode, body?.swVarMessage))
}
