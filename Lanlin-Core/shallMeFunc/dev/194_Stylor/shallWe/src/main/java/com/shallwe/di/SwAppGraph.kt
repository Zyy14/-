package com.shallwe.di

import android.app.Application
import android.content.Context
import app.cash.sqldelight.driver.android.AndroidSqliteDriver
import com.shallwe.data.auth.SwLoginRepositoryImpl
import com.shallwe.data.db.SwDatabase
import com.shallwe.data.db.SwLocalStore
import com.shallwe.data.db.SwSessionStore
import com.shallwe.data.im.SwImClient
import com.shallwe.data.network.SwCryptoInterceptor
import com.shallwe.data.network.SwEnv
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
import com.squareup.moshi.Moshi
import com.squareup.moshi.kotlin.reflect.KotlinJsonAdapterFactory
import dev.zacsweers.metro.AppScope
import dev.zacsweers.metro.DependencyGraph
import dev.zacsweers.metro.Provides
import dev.zacsweers.metro.SingleIn
import dev.zacsweers.metro.createGraphFactory
import okhttp3.OkHttpClient
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Retrofit
import retrofit2.converter.moshi.MoshiConverterFactory
import java.util.concurrent.TimeUnit

@DependencyGraph(AppScope::class)
interface SwAppGraph {
    val sessionStore: SwSessionStore
    val localStore: SwLocalStore
    val imClient: SwImClient
    val loginUseCase: SwLoginUseCase
    val homeUseCase: SwHomeUseCase
    val profileUseCase: SwProfileUseCase
    val likesUseCase: SwLikesUseCase
    val chatUseCase: SwChatUseCase
    val payUseCase: SwPayUseCase

    @DependencyGraph.Factory
    fun interface Factory {
        fun create(@Provides app: Application): SwAppGraph
    }

    @Provides
    fun context(app: Application): Context = app

    @SingleIn(AppScope::class)
    @Provides
    fun database(app: Application): SwDatabase = SwDatabase(
        AndroidSqliteDriver(
            schema = SwDatabase.Schema,
            context = app,
            name = "shallwe.db",
        ),
    )

    @SingleIn(AppScope::class)
    @Provides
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

    @SingleIn(AppScope::class)
    @Provides
    fun api(app: Application, client: OkHttpClient): SwShallWeApi {
        val moshi = Moshi.Builder().add(KotlinJsonAdapterFactory()).build()
        return Retrofit.Builder()
            .baseUrl(SwEnv.swFuncBaseUrl(app))
            .client(client)
            .addConverterFactory(MoshiConverterFactory.create(moshi))
            .build()
            .create(SwShallWeApi::class.java)
    }

    @SingleIn(AppScope::class)
    @Provides
    fun loginRepository(impl: SwLoginRepositoryImpl): SwLoginRepository = impl

    @SingleIn(AppScope::class)
    @Provides
    fun socialRepository(impl: SwSocialRepositoryImpl): SwSocialRepository = impl
}

object SwInject {
    lateinit var graph: SwAppGraph
        private set

    fun install(app: Application) {
        if (::graph.isInitialized) return
        graph = createGraphFactory<SwAppGraph.Factory>().create(app)
    }
}
