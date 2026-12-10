package com.shallwe.di

import android.app.Application
import android.content.Context
import app.cash.sqldelight.driver.android.AndroidSqliteDriver
import com.shallwe.data.auth.SwLoginRepositoryImpl
import com.shallwe.data.db.SwDatabase
import com.shallwe.data.db.SwLocalStore
import com.shallwe.data.db.SwSessionStore
import com.shallwe.data.im.SwImClient
import com.shallwe.data.media.SwOssUploader
import com.shallwe.data.network.SwCryptoInterceptor
import com.shallwe.data.network.SwEnv
import com.shallwe.data.network.SwHeaderProvider
import com.shallwe.data.pay.SwBillingGateway
import com.shallwe.data.social.SwSocialRepositoryImpl
import com.shallwe.domain.auth.SwLoginRepository
import com.shallwe.domain.auth.SwLoginUseCase
import com.shallwe.domain.social.SwChatUseCase
import com.shallwe.domain.social.SwHomeUseCase
import com.shallwe.domain.social.SwLikesUseCase
import com.shallwe.domain.social.SwPayUseCase
import com.shallwe.domain.social.SwProfileUseCase
import com.shallwe.domain.social.SwSocialRepository
import com.shallwe.module.BuildConfig
import com.shallwe.net.SwShallWeApi
import com.shallwe.net.SwShallWeRepository
import com.squareup.moshi.Moshi
import com.squareup.moshi.kotlin.reflect.KotlinJsonAdapterFactory
import me.tatarka.inject.annotations.Component
import me.tatarka.inject.annotations.Provides
import okhttp3.OkHttpClient
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Retrofit
import retrofit2.converter.moshi.MoshiConverterFactory
import java.util.concurrent.TimeUnit

@SwSingleton
@Component
abstract class SwAppComponent(@get:Provides val app: Application) {
    @Provides
    @SwSingleton
    fun context(app: Application): Context = app

    @Provides
    @SwSingleton
    fun database(app: Application): SwDatabase = SwDatabase(
        AndroidSqliteDriver(
            schema = SwDatabase.Schema,
            context = app,
            name = "shallwe.db",
        ),
    )

    @Provides
    @SwSingleton
    fun client(interceptor: SwCryptoInterceptor): OkHttpClient {
        val logging = HttpLoggingInterceptor().apply {
            level = if (BuildConfig.DEBUG) {
                HttpLoggingInterceptor.Level.BODY
            } else {
                HttpLoggingInterceptor.Level.NONE
            }
        }
        return OkHttpClient.Builder()
            .connectTimeout(10, TimeUnit.SECONDS)
            .readTimeout(10, TimeUnit.SECONDS)
            .writeTimeout(10, TimeUnit.SECONDS)
            .addInterceptor(interceptor)
            .addInterceptor(logging)
            .build()
    }

    @Provides
    @SwSingleton
    fun api(app: Application, client: OkHttpClient): SwShallWeApi {
        val moshi = Moshi.Builder().add(KotlinJsonAdapterFactory()).build()
        return Retrofit.Builder()
            .baseUrl(SwEnv.swFuncBaseUrl(app))
            .client(client)
            .addConverterFactory(MoshiConverterFactory.create(moshi))
            .build()
            .create(SwShallWeApi::class.java)
    }

    @Provides
    @SwSingleton
    fun loginRepository(impl: SwLoginRepositoryImpl): SwLoginRepository = impl

    @Provides
    @SwSingleton
    fun socialRepository(impl: SwSocialRepositoryImpl): SwSocialRepository = impl

    abstract val sessionStore: SwSessionStore
    abstract val localStore: SwLocalStore
    abstract val imClient: SwImClient
    abstract val loginUseCase: SwLoginUseCase
    abstract val homeUseCase: SwHomeUseCase
    abstract val profileUseCase: SwProfileUseCase
    abstract val likesUseCase: SwLikesUseCase
    abstract val chatUseCase: SwChatUseCase
    abstract val payUseCase: SwPayUseCase
}

object SwInject {
    lateinit var graph: SwAppComponent
        private set

    fun install(app: Application) {
        if (::graph.isInitialized) return
        graph = SwAppComponent::class.create(app)
    }
}
