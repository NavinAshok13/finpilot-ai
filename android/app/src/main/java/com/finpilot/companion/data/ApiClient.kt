package com.finpilot.companion.data

import okhttp3.OkHttpClient
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import retrofit2.http.Body
import retrofit2.http.POST
import java.util.concurrent.TimeUnit

interface FinPilotApiService {
    @POST("auth/login")
    suspend fun login(@Body body: LoginRequest): TokenResponse

    @POST("mobile/device/register")
    suspend fun registerDevice(@Body body: DeviceRegisterRequest): Map<String, Any>

    @POST("mobile/device/revoke")
    suspend fun revokeDevice(@Body body: DeviceRevokeRequest): Map<String, Any>

    @POST("mobile/transactions/sync")
    suspend fun syncTransactions(@Body body: MobileSmsSyncRequest): MobileSmsSyncResult
}

object ApiClient {
    fun create(baseUrl: String, tokenProvider: () -> String?): FinPilotApiService {
        val client = OkHttpClient.Builder()
            .connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(25, TimeUnit.SECONDS)
            .addInterceptor { chain ->
                val reqBuilder = chain.request().newBuilder()
                tokenProvider()?.let { token ->
                    reqBuilder.addHeader("Authorization", "Bearer $token")
                }
                chain.proceed(reqBuilder.build())
            }
            .build()

        val normalizedUrl = if (baseUrl.endsWith("/")) baseUrl else "$baseUrl/"
        return Retrofit.Builder()
            .baseUrl(normalizedUrl)
            .client(client)
            .addConverterFactory(GsonConverterFactory.create())
            .build()
            .create(FinPilotApiService::class.java)
    }
}
