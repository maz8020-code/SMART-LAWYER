package com.smartlawyer.lan.network

import java.net.URI

object LanValidator {
    /**
     * Strictly allows ONLY local private Office LAN addresses (RFC1918, loopback, .local)
     * and blocks all public internet or cloud hosting endpoints.
     */
    fun validateAndNormalizeBaseUrl(rawUrl: String): String {
        val trimmed = rawUrl.trim().trimEnd('/')
        if (trimmed.isEmpty()) {
            throw IllegalArgumentException("يرجى إدخال رابط خادم المكتب المحلي (مثال: http://192.168.1.10:8765)")
        }
        val withScheme = if (trimmed.startsWith("http://") || trimmed.startsWith("https://")) {
            trimmed
        } else {
            "http://$trimmed"
        }

        val uri = try {
            URI(withScheme)
        } catch (e: Exception) {
            throw IllegalArgumentException("صيغة الرابط غير صالحة. مثال صحيح: http://192.168.1.10:8765")
        }

        val scheme = uri.scheme?.lowercase() ?: ""
        if (scheme != "http" && scheme != "https") {
            throw IllegalArgumentException("البروتوكول المسموح هو http أو https على الشبكة المحلية فقط.")
        }

        val host = uri.host?.lowercase()
            ?: throw IllegalArgumentException("تعذر قراءة عنوان IP للخادم المحلي.")

        if (!isPrivateLanHost(host)) {
            throw IllegalArgumentException(
                "محظور أمنياً: تطبيق المحامي الذكي يعمل عبر شبكة المكتب المحلية (LAN) فقط ولا يتصل بالإنترنت أو الخوادم السحابية ($host)."
            )
        }

        val portPart = if (uri.port != -1) ":${uri.port}" else ""
        return "$scheme://$host$portPart"
    }

    fun isPrivateLanHost(host: String): Boolean {
        val h = host.lowercase().trim()
        if (h == "localhost" || h == "127.0.0.1" || h.endsWith(".local")) return true

        val parts = h.split('.')
        if (parts.size != 4) return false
        val nums = parts.map { it.toIntOrNull() ?: return false }
        if (nums.any { it < 0 || it > 255 }) return false

        val (a, b, _, _) = nums
        // 10.0.0.0/8
        if (a == 10) return true
        // 172.16.0.0/12
        if (a == 172 && b in 16..31) return true
        // 192.168.0.0/16
        if (a == 192 && b == 168) return true
        return false
    }
}
