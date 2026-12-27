package com.smartlawyer.lan.model

import com.google.gson.annotations.SerializedName

data class LoginResponse(
    @SerializedName("access_token") val accessToken: String,
    val user: UserProfile,
)

data class UserProfile(
    val id: String,
    val username: String,
    @SerializedName("full_name") val fullName: String,
    @SerializedName("role_code") val roleCode: String,
    @SerializedName("role_name_ar") val roleNameAr: String,
    val permissions: List<String> = emptyList(),
)

data class DashboardSummary(
    val metrics: DashboardMetrics,
)

data class DashboardMetrics(
    @SerializedName("total_clients") val totalClients: Int = 0,
    @SerializedName("cases_active") val casesActive: Int = 0,
    @SerializedName("cases_total") val casesTotal: Int = 0,
    @SerializedName("upcoming_sessions") val upcomingSessions: Int = 0,
    @SerializedName("overdue_tasks") val overdueTasks: Int = 0,
    @SerializedName("expiring_contracts_30d") val expiringContracts30d: Int = 0,
)

data class CaseItem(
    val id: String,
    @SerializedName("case_number") val caseNumber: String,
    val title: String,
    @SerializedName("case_type") val caseType: String,
    @SerializedName("court_name") val courtName: String,
    val status: String,
    @SerializedName("next_session_date") val nextSessionDate: String? = null,
)

data class SessionItem(
    val id: String,
    @SerializedName("case_id") val caseId: String,
    @SerializedName("session_date") val sessionDate: String,
    @SerializedName("session_time") val sessionTime: String? = null,
    @SerializedName("court_name") val courtName: String? = null,
    val status: String,
    @SerializedName("decision_summary") val decisionSummary: String? = null,
)

data class TaskItem(
    val id: String,
    val title: String,
    @SerializedName("due_date") val dueDate: String? = null,
    val status: String,
    @SerializedName("is_legal_deadline") val isLegalDeadline: Boolean = false,
    @SerializedName("is_overdue") val isOverdue: Boolean = false,
)

data class LegalLibraryDocItem(
    val id: String,
    @SerializedName("legislation_name") val legislationName: String,
    @SerializedName("law_category_label") val lawCategoryLabel: String? = null,
    @SerializedName("law_number") val lawNumber: String? = null,
    @SerializedName("issue_year") val issueYear: Int? = null,
    @SerializedName("legal_status") val legalStatus: String,
    @SerializedName("original_filename") val originalFilename: String,
)

data class UploadDocumentResponse(
    val id: String,
    @SerializedName("original_filename") val originalFilename: String,
    @SerializedName("sha256_hash") val sha256Hash: String,
)


data class AlertSessionItem(
    val id: String,
    @SerializedName("case_number") val caseNumber: String = "",
    @SerializedName("case_title") val caseTitle: String = "",
    @SerializedName("court_name") val courtName: String = "",
    @SerializedName("session_date") val sessionDate: String = "",
    @SerializedName("session_time") val sessionTime: String = "",
    @SerializedName("days_left") val daysLeft: Int = 0,
)

data class AlertDeadlineItem(
    val id: String,
    val title: String = "",
    @SerializedName("due_date") val dueDate: String = "",
    @SerializedName("is_overdue") val isOverdue: Boolean = false,
)

data class AlertPoaItem(
    val id: String,
    val title: String = "",
    @SerializedName("client_name") val clientName: String = "",
    @SerializedName("expiry_date") val expiryDate: String = "",
    @SerializedName("days_left") val daysLeft: Int = 0,
)

data class ProactiveAlertsResponse(
    @SerializedName("as_of") val asOf: String = "",
    @SerializedName("total_alerts") val totalAlerts: Int = 0,
    @SerializedName("sessions_48h") val sessions48h: List<AlertSessionItem> = emptyList(),
    @SerializedName("upcoming_deadlines") val upcomingDeadlines: List<AlertDeadlineItem> = emptyList(),
    @SerializedName("expiring_poas") val expiringPoas: List<AlertPoaItem> = emptyList(),
)

data class FirmIdentityInfo(
    @SerializedName("firm_name") val firmName: String = "المحامي الذكي",
    @SerializedName("managing_lawyer") val managingLawyer: String = "",
    @SerializedName("phone") val phone: String = "",
)
