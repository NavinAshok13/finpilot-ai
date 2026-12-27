package com.finpilot.companion.sms

import com.finpilot.companion.data.MobileSmsSyncItem
import java.security.MessageDigest
import java.time.LocalDate

/**
 * Configurable bank SMS parser.
 *
 * Privacy guarantees:
 * 1. Rejects OTPs, verification codes, login alerts, and promotional SMS messages.
 * 2. Extracts minimum structured financial fields only.
 * 3. Generates a deterministic SHA-256 idempotency key from normalized fields (NOT raw SMS storage).
 * 4. Unknown or ambiguous transaction formats are marked needsReview = true.
 */
object BankSmsParser {
    private val otpAndNoiseRegex = Regex(
        "\\b(otp|one[\\s\\-]?time[\\s\\-]?password|verification code|verify|login code|2fa|auth code|" +
            "do not share|never share|pin reset|mpin|pre[\\s\\-]?approved|offer|discount|win|" +
            "cashback up to|apply now|loan approved|kyc)\\b",
        RegexOption.IGNORE_CASE
    )

    private val financialKeywordRegex = Regex(
        "\\b(debited|credited|spent|withdrawn|atm|upi|imps|neft|rtgs|pos|card|a/c|acct|account|" +
            "rs\\.?|inr|₹|txn|transaction|paid|received|reversed|refund)\\b",
        RegexOption.IGNORE_CASE
    )

    private val amountRegex = Regex("(?:rs\\.?|inr|₹)\\s*([\\d,]+(?:\\.\\d{1,2})?)", RegexOption.IGNORE_CASE)
    private val accountMaskRegex = Regex(
        "(?:a/c|acct|account|card)\\s*(?:no\\.?|ending\\s*(?:with|in)?|xx+|\\*+)?\\s*[*xX]*(\\d{4})",
        RegexOption.IGNORE_CASE
    )
    private val refRegex = Regex("(?:ref(?:\\s*no\\.?)?|utr|upi\\s*ref)[:\\s#\\-]*([A-Za-z0-9]{6,22})", RegexOption.IGNORE_CASE)
    private val merchantRegex = Regex(
        "(?:\\bat\\b|\\bto\\b|\\binfo[:\\s]+|\\bvia\\b|\\bvpa\\s+)([A-Za-z0-9][A-Za-z0-9\\s.&@_\\-]{1,40}?)(?:\\s+(?:on|ref|utr|avl|bal|using|via|not|\\.|$))",
        RegexOption.IGNORE_CASE
    )

    fun parse(
        messageBody: String,
        sender: String,
        receivedDate: LocalDate = LocalDate.now()
    ): MobileSmsSyncItem? {
        val text = messageBody.trim()
        if (text.isEmpty()) return null

        // Strictly reject OTPs, auth codes, promotions, and unrelated personal messages
        if (otpAndNoiseRegex.containsMatchIn(text)) return null
        if (!financialKeywordRegex.containsMatchIn(text)) return null

        val amountStr = amountRegex.find(text)?.groupValues?.get(1)?.replace(",", "")
        val amount = amountStr?.toDoubleOrNull()
        val low = text.lowercase()

        val txType = when {
            listOf("reversed", "reversal", "refunded", "refund").any { low.contains(it) } -> "refund"
            listOf("atm", "cash withdrawal", "withdrawn from atm", "wdl").any { low.contains(it) } -> "cash_withdrawal"
            listOf("debited", "spent", "paid", "purchase", "sent", "charged").any { low.contains(it) } -> "expense"
            listOf("credited", "received", "deposited").any { low.contains(it) } -> "income"
            else -> null
        }

        val paymentMethod = when {
            low.contains("upi") -> "upi"
            low.contains("credit card") -> "credit_card"
            low.contains("debit card") || low.contains("atm") || low.contains("pos") -> "debit_card"
            listOf("neft", "imps", "rtgs").any { low.contains(it) } -> "bank_transfer"
            else -> "other"
        }

        val accountMask = accountMaskRegex.find(text)?.groupValues?.get(1)
        val reference = refRegex.find(text)?.groupValues?.get(1)
        val merchant = merchantRegex.find(text)?.groupValues?.get(1)?.trim(' ', '.', ',', '-')
        val needsReview = amount == null || txType == null || merchant.isNullOrBlank()
        val reviewReason = when {
            amount == null -> "Amount could not be reliably extracted from SMS format"
            txType == null -> "Transaction direction (debit/credit) unclear"
            merchant.isNullOrBlank() -> "Merchant unclear; queued for user review"
            else -> null
        }

        val dateIso = receivedDate.toString()
        val idempotencyKey = sha256(
            listOf(
                sender.lowercase(),
                dateIso,
                amount?.toString() ?: "none",
                txType ?: "unknown",
                reference ?: merchant ?: "no-ref"
            ).joinToString("|")
        ).take(40)

        return MobileSmsSyncItem(
            idempotencyKey = idempotencyKey,
            amount = amount,
            transactionType = txType,
            transactionDate = dateIso,
            merchant = merchant ?: sender.take(60),
            description = (merchant ?: "Bank alert ($sender)").take(150),
            accountMask = accountMask,
            bankName = sender.take(40),
            transactionReference = reference,
            paymentMethod = paymentMethod,
            currency = "INR",
            needsReview = needsReview,
            reviewReason = reviewReason
        )
    }

    private fun sha256(input: String): String {
        val digest = MessageDigest.getInstance("SHA-256").digest(input.toByteArray(Charsets.UTF_8))
        return digest.joinToString("") { "%02x".format(it) }
    }
}
