package com.shallwe.di

import app.cash.sqldelight.driver.android.AndroidSqliteDriver
import com.shallwe.data.auth.SwLoginRepositoryImpl
import com.shallwe.data.db.SwDatabase
import com.shallwe.data.db.SwLocalStore
import com.shallwe.data.db.SwSessionStore
import com.shallwe.data.im.SwImClient
import com.shallwe.data.network.SwCryptoInterceptor
import com.shallwe.data.network.SwEnv
import com.shallwe.data.network.SwHeaderProvider
import com.shallwe.data.pay.SwBillingGateway
import com.shallwe.data.media.SwOssUploader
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
import okhttp3.OkHttpClient
import okhttp3.logging.HttpLoggingInterceptor
import org.koin.android.ext.koin.androidContext
import org.koin.dsl.module
import retrofit2.Retrofit
import retrofit2.converter.moshi.MoshiConverterFactory
import java.util.concurrent.TimeUnit

val swVarAppModule = module {
    single {
        SwDatabase(
            AndroidSqliteDriver(
                schema = SwDatabase.Schema,
                context = androidContext(),
                name = "shallwe.db",
            ),
        )
    }
    single { SwSessionStore(get()) }
    single { SwLocalStore(get()) }
    single { SwImClient(androidContext(), get()) }
    single { SwBillingGateway(androidContext(), get()) }
    single { SwOssUploader(androidContext(), get()) }
    single<SwSocialRepository> { SwSocialRepositoryImpl(get(), get(), get(), get(), get()) }
    single { SwHeaderProvider(androidContext(), get()) }
    single {
        val logging = HttpLoggingInterceptor().apply {
            level = if (BuildConfig.DEBUG) {
                HttpLoggingInterceptor.Level.BODY
            } else {
                HttpLoggingInterceptor.Level.NONE
            }
        }
        OkHttpClient.Builder()
            .connectTimeout(10, TimeUnit.SECONDS)
            .readTimeout(10, TimeUnit.SECONDS)
            .writeTimeout(10, TimeUnit.SECONDS)
            .addInterceptor(SwCryptoInterceptor(get()))
            .addInterceptor(logging)
            .build()
    }
    single {
        val moshi = Moshi.Builder().add(KotlinJsonAdapterFactory()).build()
        Retrofit.Builder()
            .baseUrl(SwEnv.swFuncBaseUrl(androidContext()))
            .client(get())
            .addConverterFactory(MoshiConverterFactory.create(moshi))
            .build()
            .create(SwShallWeApi::class.java)
    }
    single { SwShallWeRepository(get(), get()) }
    single<SwLoginRepository> { SwLoginRepositoryImpl(get(), get(), get()) }
    factory { SwLoginUseCase(get()) }
    factory { SwHomeUseCase(get()) }
    factory { SwProfileUseCase(get()) }
    factory { SwLikesUseCase(get()) }
    factory { SwChatUseCase(get()) }
    factory { SwPayUseCase(get(), get(), get()) }
}
