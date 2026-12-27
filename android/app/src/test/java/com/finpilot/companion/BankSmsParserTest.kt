package com.finpilot.companion

import com.finpilot.companion.sms.BankSmsParser
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate

class BankSmsParserTest {
    private val testDate = LocalDate.of(2026, 12, 15)

    @Test
    fun rejectsOtpAndPersonalMessages() {
        assertNull(BankSmsParser.parse("Your OTP is 482910. Do not share it with anyone.", "VM-AUTH", testDate))
        assertNull(BankSmsParser.parse("Hey, let's catch up for dinner at 8pm.", "+919999999999", testDate))
        assertNull(BankSmsParser.parse("Pre-approved loan offer! Get 10% discount apply now.", "VK-PROMO", testDate))
    }

    @Test
    fun parsesUpiDebitSms() {
        val parsed = BankSmsParser.parse(
            "INR 450.00 debited from A/c XX1234 on 15-12-26 via UPI to Swiggy Ref 612345678901.",
            "VK-HDFCBK",
            testDate
        )
        assertNotNull(parsed)
        assertEquals(450.0, parsed!!.amount!!, 0.001)
        assertEquals("expense", parsed.transactionType)
        assertEquals("upi", parsed.paymentMethod)
        assertEquals("1234", parsed.accountMask)
        assertEquals("612345678901", parsed.transactionReference)
        assertFalse(parsed.needsReview)
    }

    @Test
    fun parsesAtmWithdrawalAsCashWithdrawal() {
        val parsed = BankSmsParser.parse(
            "Rs.2,000.00 withdrawn from ATM using Debit Card XX5678 on 15-12-26.",
            "AD-ICICIB",
            testDate
        )
        assertNotNull(parsed)
        assertEquals(2000.0, parsed!!.amount!!, 0.001)
        assertEquals("cash_withdrawal", parsed.transactionType)
        assertEquals("debit_card", parsed.paymentMethod)
    }

    @Test
    fun flagsUnknownFormatForReview() {
        val parsed = BankSmsParser.parse(
            "Bank alert for A/c XX9999 txn reference pending confirmation.",
            "VK-MYBANK",
            testDate
        )
        assertNotNull(parsed)
        assertTrue(parsed!!.needsReview)
    }
}
