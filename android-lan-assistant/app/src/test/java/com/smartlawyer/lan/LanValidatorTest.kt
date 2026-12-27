package com.smartlawyer.lan

import com.smartlawyer.lan.network.LanValidator
import org.junit.Assert.*
import org.junit.Test

class LanValidatorTest {
    @Test
    fun acceptsPrivateOfficeLanUrls() {
        assertEquals("http://192.168.1.10:8765", LanValidator.validateAndNormalizeBaseUrl("http://192.168.1.10:8765/"))
        assertEquals("http://10.0.0.5:8765", LanValidator.validateAndNormalizeBaseUrl("10.0.0.5:8765"))
        assertEquals("https://172.16.4.20:8765", LanValidator.validateAndNormalizeBaseUrl("https://172.16.4.20:8765"))
        assertEquals("http://127.0.0.1:8765", LanValidator.validateAndNormalizeBaseUrl("http://127.0.0.1:8765"))
    }

    @Test
    fun blocksCloudAndPublicInternetHosts() {
        val forbidden = listOf(
            "https://firebase.google.com",
            "https://db.supabase.co",
            "https://api.openai.com",
            "http://8.8.8.8:8765",
            "https://example.com:8765",
        )
        for (url in forbidden) {
            try {
                LanValidator.validateAndNormalizeBaseUrl(url)
                fail("Expected cloud/public host to be rejected: $url")
            } catch (expected: IllegalArgumentException) {
                assertTrue(expected.message!!.contains("LAN"))
            }
        }
    }
}
