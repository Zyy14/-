package com.shallwe.data.network

import com.shallwe.module.BuildConfig
import okhttp3.Interceptor
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import okio.Buffer
import org.json.JSONObject
import java.util.UUID

import dev.zacsweers.metro.AppScope
import dev.zacsweers.metro.Inject
import dev.zacsweers.metro.SingleIn

@SingleIn(AppScope::class)
@Inject
class SwCryptoInterceptor(
    private val swVarHeaders: SwHeaderProvider,
) : Interceptor {
    override fun intercept(chain: Interceptor.Chain): Response {
        val request = chain.request()
        if (!request.url.isHttps) {
            val plain = request.newBuilder()
                .header("x-tid", "")
                .header("x-arg", "")
                .header("x-inf", swVarHeaders.swFuncHeaderInfo().swFuncToHttpHeader())
                .build()
            return chain.proceed(plain)
        }

        val key = SwNetCrypto.swFuncRandomSecretKey()
        val buffer = Buffer()
        request.body?.writeTo(buffer)
        val charset = request.body?.contentType()?.charset(Charsets.UTF_8) ?: Charsets.UTF_8
        val plainBody = buffer.readString(charset)
        val wrapped = JSONObject().put("data", SwNetCrypto.swFuncEncrypt(plainBody, key)).toString()
        val encrypted = request.newBuilder()
            .header("x-tid", "A-${UUID.randomUUID().toString().replace("-", "")}")
            .header("x-arg", SwNetCrypto.swFuncEncryptKey(key, BuildConfig.NET_PUBLIC_KEY))
            .header("x-inf", SwNetCrypto.swFuncEncrypt(swVarHeaders.swFuncHeaderInfo(), key))
            .post(wrapped.toRequestBody(request.body?.contentType() ?: "application/json".toMediaType()))
            .build()

        val response = chain.proceed(encrypted)
        val body = response.body ?: return response
        if (!response.isSuccessful) return response
        val decrypted = SwNetCrypto.swFuncDecrypt(body.string(), key)
        return response.newBuilder()
            .body(decrypted.toResponseBody("application/json; charset=UTF-8".toMediaType()))
            .build()
    }
}

private fun String.swFuncToHttpHeader(): String {
    val buffer = StringBuilder()
    for (char in this) {
        if (char <= '\u001f' || char >= '\u007f') {
            buffer.append(String.format("\\u%04x", char.code))
        } else {
            buffer.append(char)
        }
    }
    return buffer.toString()
}
