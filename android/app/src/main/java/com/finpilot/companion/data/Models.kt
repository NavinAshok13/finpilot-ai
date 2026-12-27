package com.finpilot.companion.data

import com.google.gson.annotations.SerializedName

data class LoginRequest(
    val email: String,
    val password: String
)

data class UserSummary(
    val id: String,
    @SerializedName("full_name") val fullName: String,
    val email: String
)

data class TokenResponse(
    @SerializedName("access_token") val accessToken: String,
    @SerializedName("refresh_token") val refreshToken: String,
    val user: UserSummary
)

data class DeviceRegisterRequest(
    @SerializedName("device_name") val deviceName: String,
    @SerializedName("device_identifier") val deviceIdentifier: String,
    val platform: String = "android",
    @SerializedName("sms_permission_granted") val smsPermissionGranted: Boolean
)

data class DeviceRevokeRequest(
    @SerializedName("device_identifier") val deviceIdentifier: String
)

data class MobileSmsSyncItem(
    @SerializedName("idempotency_key") val idempotencyKey: String,
    val amount: Double? = null,
    @SerializedName("transaction_type") val transactionType: String? = null,
    @SerializedName("transaction_date") val transactionDate: String? = null,
    val merchant: String? = null,
    val description: String? = null,
    @SerializedName("account_mask") val accountMask: String? = null,
    @SerializedName("bank_name") val bankName: String? = null,
    @SerializedName("transaction_reference") val transactionReference: String? = null,
    @SerializedName("payment_method") val paymentMethod: String? = null,
    val currency: String = "INR",
    @SerializedName("needs_review") val needsReview: Boolean = false,
    @SerializedName("review_reason") val reviewReason: String? = null
)

data class MobileSmsSyncRequest(
    @SerializedName("device_identifier") val deviceIdentifier: String,
    val transactions: List<MobileSmsSyncItem>
)

data class MobileSmsSyncResult(
    val synced: Int,
    val duplicates: Int,
    @SerializedName("queued_for_review") val queuedForReview: Int,
    val failed: Int
)
