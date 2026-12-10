package com.whispr.data.runtime

import android.app.Application
import com.whispr.data.auth.SwLoginRepositoryImpl
import com.whispr.data.db.SwLocalStore
import com.whispr.data.db.SwSessionStore
import com.whispr.data.im.SwImClient
import com.whispr.data.media.SwOssUploader
import com.whispr.data.network.SwCryptoInterceptor
import com.whispr.data.network.SwEnv
import com.whispr.data.network.SwHeaderProvider
import com.whispr.data.pay.SwBillingGateway
import com.whispr.data.social.SwSocialRepositoryImpl
import com.whispr.domain.auth.SwLoginRepository
import com.whispr.domain.social.SwSocialRepository
import com.whispr.host.SwHostConfig
import com.whispr.impl.BuildConfig
import com.whispr.net.SwShallWeApi
import com.squareup.moshi.Moshi
import com.squareup.moshi.kotlin.reflect.KotlinJsonAdapterFactory
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import okhttp3.OkHttpClient
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Retrofit
import retrofit2.converter.moshi.MoshiConverterFactory
import java.util.concurrent.TimeUnit

object SwAppRuntime {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val ready = CompletableDeferred<Unit>()

    lateinit var session: SwSessionStore
        private set
    lateinit var local: SwLocalStore
        private set
    lateinit var im: SwImClient
        private set
    private lateinit var remote: com.whispr.net.SwShallWeRepository
    private lateinit var oss: SwOssUploader
    private lateinit var billing: SwBillingGateway

    fun install(app: Application) {
        if (::session.isInitialized) return
        session = SwSessionStore(app)
        local = SwLocalStore(app)
        val headers = SwHeaderProvider(app, session)
        val logging = HttpLoggingInterceptor().apply {
            level = if (BuildConfig.DEBUG) HttpLoggingInterceptor.Level.BASIC else HttpLoggingInterceptor.Level.NONE
        }
        val client = OkHttpClient.Builder()
            .connectTimeout(10, TimeUnit.SECONDS)
            .readTimeout(10, TimeUnit.SECONDS)
            .writeTimeout(10, TimeUnit.SECONDS)
            .addInterceptor(SwCryptoInterceptor(headers))
            .addInterceptor(logging)
            .build()
        val moshi = Moshi.Builder().add(KotlinJsonAdapterFactory()).build()
        val api = Retrofit.Builder()
            .baseUrl(SwEnv.swFuncBaseUrl(app))
            .client(client)
            .addConverterFactory(MoshiConverterFactory.create(moshi))
            .build()
            .create(SwShallWeApi::class.java)
        remote = com.whispr.net.SwShallWeRepository(api, session)
        im = SwImClient(app, session)
        oss = SwOssUploader(app, remote)
        billing = SwBillingGateway(app, remote)
        im.swFuncInit()
        scope.launch {
            session.swFuncHydrate()
            local.swFuncHydrate()
            ready.complete(Unit)
            if (!SwHostConfig.swVarSyncImWhenHostConnected) im.swFuncConnect()
        }
    }

    suspend fun awaitReady() {
        ready.await()
    }

    fun socialRepository(): SwSocialRepository = SwSocialRepositoryImpl(remote, local, session, im, oss)

    fun loginRepository(): SwLoginRepository = SwLoginRepositoryImpl(remote, session, im)

    fun billing(): SwBillingGateway = billing
}
