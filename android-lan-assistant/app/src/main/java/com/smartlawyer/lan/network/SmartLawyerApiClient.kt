package com.smartlawyer.lan.network

import com.google.gson.Gson
import com.google.gson.JsonObject
import com.google.gson.reflect.TypeToken
import com.smartlawyer.lan.model.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException
import java.util.concurrent.TimeUnit

class SmartLawyerApiClient(rawBaseUrl: String) {
    val baseUrl: String = LanValidator.validateAndNormalizeBaseUrl(rawBaseUrl)
    private val gson = Gson()
    private val jsonMedia = "application/json; charset=utf-8".toMediaType()

    private val client = OkHttpClient.Builder()
        .connectTimeout(8, TimeUnit.SECONDS)
        .readTimeout(25, TimeUnit.SECONDS)
        .writeTimeout(45, TimeUnit.SECONDS)
        .build()

    private fun parseError(body: String?, code: Int): String {
        if (!body.isNullOrBlank()) {
            try {
                val obj = gson.fromJson(body, JsonObject::class.java)
                if (obj != null && obj.has("detail")) {
                    return obj.get("detail").asString
                }
            } catch (_: Exception) {
            }
        }
        return "خطأ في الاتصال بالخادم المحلي (رمز $code)"
    }

    suspend fun checkHealth(): Boolean = withContext(Dispatchers.IO) {
        val req = Request.Builder().url("$baseUrl/api/v1/health").get().build()
        client.newCall(req).execute().use { resp ->
            resp.isSuccessful
        }
    }

    suspend fun login(username: String, password: String): LoginResponse = withContext(Dispatchers.IO) {
        val payload = gson.toJson(mapOf("username" to username.trim(), "password" to password))
        val req = Request.Builder()
            .url("$baseUrl/api/v1/auth/login")
            .post(payload.toRequestBody(jsonMedia))
            .build()
        client.newCall(req).execute().use { resp ->
            val text = resp.body?.string()
            if (!resp.isSuccessful || text == null) {
                throw IOException(parseError(text, resp.code))
            }
            gson.fromJson(text, LoginResponse::class.java)
        }
    }

    private suspend fun getJson(path: String, token: String): String = withContext(Dispatchers.IO) {
        val req = Request.Builder()
            .url("$baseUrl/api/v1$path")
            .header("Authorization", "Bearer $token")
            .get()
            .build()
        client.newCall(req).execute().use { resp ->
            val text = resp.body?.string()
            if (!resp.isSuccessful || text == null) {
                throw IOException(parseError(text, resp.code))
            }
            text
        }
    }

    suspend fun getDashboard(token: String): DashboardSummary {
        return gson.fromJson(getJson("/dashboard/summary", token), DashboardSummary::class.java)
    }

    suspend fun listCases(token: String): List<CaseItem> {
        val type = object : TypeToken<List<CaseItem>>() {}.type
        return gson.fromJson(getJson("/cases", token), type)
    }

    suspend fun listSessions(token: String): List<SessionItem> {
        val type = object : TypeToken<List<SessionItem>>() {}.type
        return gson.fromJson(getJson("/sessions", token), type)
    }

    suspend fun listTasks(token: String): List<TaskItem> {
        val type = object : TypeToken<List<TaskItem>>() {}.type
        return gson.fromJson(getJson("/tasks", token), type)
    }


    suspend fun getProactiveAlerts(token: String): ProactiveAlertsResponse {
        return gson.fromJson(getJson("/calendar/alerts", token), ProactiveAlertsResponse::class.java)
    }

    suspend fun getFirmIdentity(token: String): FirmIdentityInfo {
        return gson.fromJson(getJson("/settings/firm", token), FirmIdentityInfo::class.java)
    }

    suspend fun listLegalLibraryDocs(token: String): List<LegalLibraryDocItem> {
        val type = object : TypeToken<List<LegalLibraryDocItem>>() {}.type
        return gson.fromJson(getJson("/legal-library/documents", token), type)
    }

    suspend fun uploadDocument(
        token: String,
        caseId: String,
        docCategory: String,
        filename: String,
        mimeType: String,
        fileBytes: ByteArray,
    ): UploadDocumentResponse = withContext(Dispatchers.IO) {
        val body = MultipartBody.Builder()
            .setType(MultipartBody.FORM)
            .addFormDataPart("case_id", caseId)
            .addFormDataPart("doc_category", docCategory)
            .addFormDataPart(
                "file",
                filename,
                fileBytes.toRequestBody(mimeType.toMediaType()),
            )
            .build()

        val req = Request.Builder()
            .url("$baseUrl/api/v1/documents/upload")
            .header("Authorization", "Bearer $token")
            .post(body)
            .build()

        client.newCall(req).execute().use { resp ->
            val text = resp.body?.string()
            if (!resp.isSuccessful || text == null) {
                throw IOException(parseError(text, resp.code))
            }
            gson.fromJson(text, UploadDocumentResponse::class.java)
        }
    }
}
