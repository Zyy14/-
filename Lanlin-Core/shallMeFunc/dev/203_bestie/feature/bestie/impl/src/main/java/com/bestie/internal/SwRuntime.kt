package com.bestie.internal

import android.app.Application
import com.bestie.data.auth.SwLoginRepositoryImpl
import com.bestie.data.db.SwLocalStore
import com.bestie.data.db.SwSessionStore
import com.bestie.data.im.SwImClient
import com.bestie.data.media.SwOssUploader
import com.bestie.data.network.SwCryptoInterceptor
import com.bestie.data.network.SwEnv
import com.bestie.data.network.SwHeaderProvider
import com.bestie.data.pay.SwBillingGateway
import com.bestie.data.social.SwSocialRepositoryImpl
import com.bestie.domain.auth.SwLoginUseCase
import com.bestie.domain.social.SwChatUseCase
import com.bestie.domain.social.SwHomeUseCase
import com.bestie.domain.social.SwLikesUseCase
import com.bestie.domain.social.SwPayUseCase
import com.bestie.domain.social.SwProfileUseCase
import com.bestie.impl.BuildConfig
import com.bestie.net.SwShallWeApi
import com.bestie.net.SwShallWeRepository
import com.squareup.moshi.Moshi
import com.squareup.moshi.kotlin.reflect.KotlinJsonAdapterFactory
import okhttp3.OkHttpClient
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Retrofit
import retrofit2.converter.moshi.MoshiConverterFactory
import java.util.concurrent.TimeUnit

class SwRuntime private constructor(app: Application) {
    val session: SwSessionStore = SwSessionStore(app)
    val local: SwLocalStore = SwLocalStore(app)
    private val headers = SwHeaderProvider(app, session)
    private val client: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(10, TimeUnit.SECONDS)
        .readTimeout(10, TimeUnit.SECONDS)
        .writeTimeout(10, TimeUnit.SECONDS)
        .addInterceptor(SwCryptoInterceptor(headers))
        .addInterceptor(
            HttpLoggingInterceptor().apply {
                level = if (BuildConfig.DEBUG) {
                    HttpLoggingInterceptor.Level.BODY
                } else {
                    HttpLoggingInterceptor.Level.NONE
                }
            },
        )
        .build()
    val api: SwShallWeApi by lazy {
        val moshi = Moshi.Builder().add(KotlinJsonAdapterFactory()).build()
        Retrofit.Builder()
            .baseUrl(SwEnv.swFuncBaseUrl(app))
            .client(client)
            .addConverterFactory(MoshiConverterFactory.create(moshi))
            .build()
            .create(SwShallWeApi::class.java)
    }
    val remote: SwShallWeRepository by lazy { SwShallWeRepository(api, session) }
    val im: SwImClient = SwImClient(app, session)
    val repository: SwSocialRepositoryImpl by lazy {
        SwSocialRepositoryImpl(remote, local, session, im, SwOssUploader(app, remote))
    }
    val loginUseCase: SwLoginUseCase by lazy { SwLoginUseCase(SwLoginRepositoryImpl(remote, session, im)) }
    val homeUseCase: SwHomeUseCase by lazy { SwHomeUseCase(repository) }
    val profileUseCase: SwProfileUseCase by lazy { SwProfileUseCase(repository) }
    val likesUseCase: SwLikesUseCase by lazy { SwLikesUseCase(repository) }
    val chatUseCase: SwChatUseCase by lazy { SwChatUseCase(repository) }
    val payUseCase: SwPayUseCase by lazy { SwPayUseCase(repository, SwBillingGateway(app, remote), session) }

    companion object {
        @Volatile
        private var instance: SwRuntime? = null

        fun swFuncInstall(app: Application) {
            if (instance != null) return
            instance = SwRuntime(app)
        }

        fun swFuncGet(): SwRuntime = instance ?: error("Bestie runtime is not installed")
    }
}
