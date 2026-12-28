package com.smartlawyer.lan.ui

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.FileProvider
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions
import com.smartlawyer.lan.model.*
import com.smartlawyer.lan.network.SmartLawyerApiClient
import kotlinx.coroutines.launch
import java.io.File

private val NavyPrimary = Color(0xFF1A365D)
private val EmeraldOk = Color(0xFF047857)
private val AmberWarn = Color(0xFFB45309)
private val SurfaceBg = Color(0xFFF8FAFC)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SmartLawyerLanRoot(onReadOnlyModeChanged: (Boolean) -> Unit) {
    val context = LocalContext.current
    val prefs = remember { context.getSharedPreferences("smart_lawyer_lan_prefs", Context.MODE_PRIVATE) }
    val scope = rememberCoroutineScope()

    var serverUrl by remember { mutableStateOf(prefs.getString("server_url", "http://192.168.1.10:8765") ?: "http://192.168.1.10:8765") }
    var username by remember { mutableStateOf(prefs.getString("last_username", "") ?: "") }
    var password by remember { mutableStateOf("") }

    var token by remember { mutableStateOf<String?>(null) }
    var currentUser by remember { mutableStateOf<UserProfile?>(null) }
    var apiClient by remember { mutableStateOf<SmartLawyerApiClient?>(null) }

    var statusMsg by remember { mutableStateOf<String?>(null) }
    var errorMsg by remember { mutableStateOf<String?>(null) }
    var loading by remember { mutableStateOf(false) }

    // Update Android FLAG_SECURE hardware screenshot protection automatically for read_only accounts
    LaunchedEffect(currentUser) {
        onReadOnlyModeChanged(currentUser?.roleCode == "read_only")
    }

    CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Rtl) {
        MaterialTheme(
            colorScheme = lightColorScheme(
                primary = NavyPrimary,
                secondary = EmeraldOk,
                background = SurfaceBg,
                surface = Color.White,
            )
        ) {
            fun connectToServer(targetUrl: String, fromQr: Boolean = false) {
                scope.launch {
                    loading = true; errorMsg = null; statusMsg = null
                    try {
                        val cli = SmartLawyerApiClient(targetUrl)
                        serverUrl = cli.baseUrl
                        val ok = cli.checkHealth()
                        if (ok) {
                            prefs.edit().putString("server_url", cli.baseUrl).apply()
                            statusMsg = if (fromQr) {
                                "✓ تم قراءة QR والاتصال تلقائياً بخادم المكتب (${cli.baseUrl})"
                            } else {
                                "✓ تم الاتصال بنجاح بخادم المكتب المحلي (${cli.baseUrl})"
                            }
                        } else {
                            errorMsg = "تم التقاط الرابط (${cli.baseUrl}) لكن الخادم لا يستجيب. تأكد من الاتصال بنفس شبكة الواي فاي."
                        }
                    } catch (e: Exception) {
                        errorMsg = e.message ?: "تعذر الاتصال بالخادم المحلي."
                    } finally {
                        loading = false
                    }
                }
            }

            if (token == null || currentUser == null || apiClient == null) {
                LoginLanScreen(
                    serverUrl = serverUrl,
                    onServerUrlChange = { serverUrl = it },
                    username = username,
                    onUsernameChange = { username = it },
                    password = password,
                    onPasswordChange = { password = it },
                    loading = loading,
                    statusMsg = statusMsg,
                    errorMsg = errorMsg,
                    onQrScanned = { scannedUrl -> connectToServer(scannedUrl, fromQr = true) },
                    onTestConnection = { connectToServer(serverUrl, fromQr = false) },
                    onLogin = {
                        scope.launch {
                            loading = true; errorMsg = null; statusMsg = null
                            try {
                                val cli = SmartLawyerApiClient(serverUrl)
                                val res = cli.login(username, password)
                                prefs.edit()
                                    .putString("server_url", cli.baseUrl)
                                    .putString("last_username", username.trim())
                                    .apply()
                                apiClient = cli
                                token = res.accessToken
                                currentUser = res.user
                                password = ""
                            } catch (e: Exception) {
                                errorMsg = e.message ?: "بيانات الدخول غير صحيحة."
                            } finally {
                                loading = false
                            }
                        }
                    }
                )
            } else {
                MainWorkspaceScreen(
                    client = apiClient!!,
                    token = token!!,
                    user = currentUser!!,
                    onLogout = {
                        token = null
                        currentUser = null
                        statusMsg = null
                        errorMsg = null
                    }
                )
            }
        }
    }
}

@Composable
private fun LoginLanScreen(
    serverUrl: String,
    onServerUrlChange: (String) -> Unit,
    username: String,
    onUsernameChange: (String) -> Unit,
    password: String,
    onPasswordChange: (String) -> Unit,
    loading: Boolean,
    statusMsg: String?,
    errorMsg: String?,
    onQrScanned: (String) -> Unit,
    onTestConnection: () -> Unit,
    onLogin: () -> Unit,
) {
    val qrLauncher = rememberLauncherForActivityResult(ScanContract()) { result ->
        val scanned = result.contents?.trim()
        if (!scanned.isNullOrBlank()) {
            onQrScanned(scanned)
        }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(NavyPrimary)
            .padding(20.dp)
            .verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Card(
            modifier = Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(16.dp),
            colors = CardDefaults.cardColors(containerColor = Color.White),
        ) {
            Column(modifier = Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text("المحامي الذكي – مساعد LAN", fontSize = 22.sp, fontWeight = FontWeight.Bold, color = NavyPrimary)
                Text(
                    "● اتصال محلي مباشر بكمبيوتر المكتب عبر الواي فاي (بدون إنترنت أو سحابة)",
                    fontSize = 13.sp,
                    color = EmeraldOk,
                    fontWeight = FontWeight.Medium,
                )

                if (statusMsg != null) {
                    Text(statusMsg, color = EmeraldOk, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                }
                if (errorMsg != null) {
                    Text(errorMsg, color = Color(0xFFB91C1C), fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                }

                Button(
                    onClick = {
                        val opts = ScanOptions().apply {
                            setDesiredBarcodeFormats(ScanOptions.QR_CODE)
                            setPrompt("وجّه الكاميرا نحو رمز QR الظاهر على شاشة كمبيوتر المكتب")
                            setBeepEnabled(true)
                            setOrientationLocked(false)
                        }
                        qrLauncher.launch(opts)
                    },
                    enabled = !loading,
                    colors = ButtonDefaults.buttonColors(containerColor = EmeraldOk),
                    modifier = Modifier.fillMaxWidth().height(48.dp),
                ) {
                    Icon(Icons.Default.QrCodeScanner, contentDescription = null)
                    Spacer(Modifier.width(8.dp))
                    Text("مسح رمز QR للربط التلقائي", fontSize = 15.sp, fontWeight = FontWeight.Bold)
                }

                OutlinedTextField(
                    value = serverUrl,
                    onValueChange = onServerUrlChange,
                    label = { Text("رابط خادم المكتب المحلي (LAN URL)") },
                    placeholder = { Text("http://192.168.1.10:8765") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )

                OutlinedButton(
                    onClick = onTestConnection,
                    enabled = !loading,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text("فحص الاتصال بالخادم المحلي")
                }

                HorizontalDivider()

                OutlinedTextField(
                    value = username,
                    onValueChange = onUsernameChange,
                    label = { Text("اسم المستخدم") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )

                OutlinedTextField(
                    value = password,
                    onValueChange = onPasswordChange,
                    label = { Text("كلمة المرور") },
                    visualTransformation = PasswordVisualTransformation(),
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )

                Button(
                    onClick = onLogin,
                    enabled = !loading && username.isNotBlank() && password.isNotBlank(),
                    modifier = Modifier.fillMaxWidth().height(48.dp),
                ) {
                    Text(if (loading) "جارٍ الاتصال..." else "تسجيل الدخول للمكتب", fontSize = 15.sp)
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun MainWorkspaceScreen(
    client: SmartLawyerApiClient,
    token: String,
    user: UserProfile,
    onLogout: () -> Unit,
) {
    val isReadOnly = user.roleCode == "read_only"
    val scope = rememberCoroutineScope()
    var selectedTab by remember { mutableStateOf(0) }

    var summary by remember { mutableStateOf<DashboardSummary?>(null) }
    var cases by remember { mutableStateOf<List<CaseItem>>(emptyList()) }
    var sessions by remember { mutableStateOf<List<SessionItem>>(emptyList()) }
    var tasks by remember { mutableStateOf<List<TaskItem>>(emptyList()) }
    var laws by remember { mutableStateOf<List<LegalLibraryDocItem>>(emptyList()) }
    var proactiveAlerts by remember { mutableStateOf<ProactiveAlertsResponse?>(null) }
    var firmInfo by remember { mutableStateOf<FirmIdentityInfo?>(null) }
    var err by remember { mutableStateOf<String?>(null) }
    var refreshing by remember { mutableStateOf(false) }

    fun loadAll() {
        scope.launch {
            refreshing = true; err = null
            try {
                summary = runCatching { client.getDashboard(token) }.getOrNull()
                cases = runCatching { client.listCases(token) }.getOrDefault(emptyList())
                sessions = runCatching { client.listSessions(token) }.getOrDefault(emptyList())
                tasks = runCatching { client.listTasks(token) }.getOrDefault(emptyList())
                laws = runCatching { client.listLegalLibraryDocs(token) }.getOrDefault(emptyList())
                proactiveAlerts = runCatching { client.getProactiveAlerts(token) }.getOrNull()
                firmInfo = runCatching { client.getFirmIdentity(token) }.getOrNull()
            } catch (e: Exception) {
                err = e.message
            } finally {
                refreshing = false
            }
        }
    }

    LaunchedEffect(Unit) { loadAll() }

    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    Column {
                        Text(firmInfo?.firmName?.ifBlank { "المحامي الذكي (LAN v1.8.0)" } ?: "المحامي الذكي (LAN v1.8.0)", fontSize = 16.sp, fontWeight = FontWeight.Bold, color = Color.White)
                        Text("${user.fullName} — ${user.roleNameAr}", fontSize = 12.sp, color = Color(0xFFCBD5E1))
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(containerColor = NavyPrimary),
                actions = {
                    IconButton(onClick = { loadAll() }) {
                        Icon(Icons.Default.Refresh, contentDescription = "تحديث", tint = Color.White)
                    }
                    IconButton(onClick = onLogout) {
                        Icon(Icons.Default.ExitToApp, contentDescription = "خروج", tint = Color.White)
                    }
                }
            )
        },
        bottomBar = {
            NavigationBar {
                NavigationBarItem(
                    selected = selectedTab == 0,
                    onClick = { selectedTab = 0 },
                    icon = { Icon(Icons.Default.Home, contentDescription = null) },
                    label = { Text("الرئيسية") }
                )
                NavigationBarItem(
                    selected = selectedTab == 1,
                    onClick = { selectedTab = 1 },
                    icon = { Icon(Icons.Default.Folder, contentDescription = null) },
                    label = { Text("القضايا") }
                )
                NavigationBarItem(
                    selected = selectedTab == 2,
                    onClick = { selectedTab = 2 },
                    icon = { Icon(Icons.Default.DateRange, contentDescription = null) },
                    label = { Text("الجلسات") }
                )
                if (!isReadOnly) {
                    NavigationBarItem(
                        selected = selectedTab == 3,
                        onClick = { selectedTab = 3 },
                        icon = { Icon(Icons.Default.AddAPhoto, contentDescription = null) },
                        label = { Text("تصوير/رفع") }
                    )
                }
                NavigationBarItem(
                    selected = selectedTab == 4,
                    onClick = { selectedTab = 4 },
                    icon = { Icon(Icons.Default.MenuBook, contentDescription = null) },
                    label = { Text("القوانين") }
                )
            }
        }
    ) { padding ->
        Column(modifier = Modifier.fillMaxSize().padding(padding).padding(12.dp)) {
            val al = proactiveAlerts
            if (al != null && al.totalAlerts > 0) {
                Card(
                    colors = CardDefaults.cardColors(containerColor = Color(0xFFFFFBEB)),
                    modifier = Modifier.fillMaxWidth().padding(bottom = 8.dp),
                ) {
                    Column(modifier = Modifier.padding(10.dp), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                        Text(
                            "تنبيهات استباقية (${al.totalAlerts}): جلسات 48 ساعة (${al.sessions48h.size}) • مواعيد طعن (${al.upcomingDeadlines.size}) • وكالات (${al.expiringPoas.size})",
                            fontSize = 12.5.sp,
                            fontWeight = FontWeight.Bold,
                            color = AmberWarn,
                        )
                        al.sessions48h.take(2).forEach { s ->
                            Text(
                                "• ${s.sessionDate} ${s.sessionTime} — ${s.caseTitle} (${s.courtName})",
                                fontSize = 12.sp,
                                color = Color(0xFF78350F),
                            )
                        }
                    }
                }
            }
            if (isReadOnly) {
                Card(
                    colors = CardDefaults.cardColors(containerColor = Color(0xFFFEF3C7)),
                    modifier = Modifier.fillMaxWidth().padding(bottom = 8.dp),
                ) {
                    Text(
                        "🔒 وضع القراءة فقط مفعّل: التصوير والرفع والتقاط الشاشة محظورة أمنياً على هذا الحساب.",
                        modifier = Modifier.padding(10.dp),
                        fontSize = 12.5.sp,
                        color = AmberWarn,
                        fontWeight = FontWeight.SemiBold,
                    )
                }
            }
            if (refreshing) {
                LinearProgressIndicator(modifier = Modifier.fillMaxWidth().padding(bottom = 8.dp))
            }
            if (err != null) {
                Text(err!!, color = Color(0xFFB91C1C), fontSize = 13.sp, modifier = Modifier.padding(bottom = 8.dp))
            }

            when (selectedTab) {
                0 -> DashboardTab(summary, client.baseUrl)
                1 -> CasesTab(cases)
                2 -> SessionsTasksTab(sessions, tasks)
                3 -> if (!isReadOnly) ScanUploadTab(client, token, cases) { loadAll() }
                4 -> LegalLibraryTab(laws)
            }
        }
    }
}

@Composable
private fun DashboardTab(summary: DashboardSummary?, hostUrl: String) {
    val m = summary?.metrics
    Column(verticalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.verticalScroll(rememberScrollState())) {
        Card(colors = CardDefaults.cardColors(containerColor = Color(0xFFECFDF5)), modifier = Modifier.fillMaxWidth()) {
            Column(modifier = Modifier.padding(14.dp)) {
                Text("متصل بخادم المكتب المحلي", fontWeight = FontWeight.Bold, color = EmeraldOk)
                Text(hostUrl, fontSize = 13.sp, color = NavyPrimary)
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxWidth()) {
            KpiBox("القضايا النشطة", "${m?.casesActive ?: 0}", Modifier.weight(1f))
            KpiBox("الجلسات القادمة", "${m?.upcomingSessions ?: 0}", Modifier.weight(1f))
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxWidth()) {
            KpiBox("مهام متأخرة", "${m?.overdueTasks ?: 0}", Modifier.weight(1f))
            KpiBox("الموكلون", "${m?.totalClients ?: 0}", Modifier.weight(1f))
        }
    }
}

@Composable
private fun KpiBox(label: String, value: String, modifier: Modifier = Modifier) {
    Card(modifier = modifier, colors = CardDefaults.cardColors(containerColor = Color.White)) {
        Column(modifier = Modifier.padding(14.dp)) {
            Text(label, fontSize = 13.sp, color = Color(0xFF475569))
            Text(value, fontSize = 24.sp, fontWeight = FontWeight.Bold, color = NavyPrimary)
        }
    }
}

@Composable
private fun CasesTab(cases: List<CaseItem>) {
    if (cases.isEmpty()) {
        Text("لا توجد قضايا مصرح بها حالياً.", color = Color(0xFF64748B))
        return
    }
    LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        items(cases) { c ->
            Card(modifier = Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = Color.White)) {
                Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text("${c.caseNumber} — ${c.title}", fontWeight = FontWeight.Bold, color = NavyPrimary)
                    Text("${c.caseType} | ${c.courtName}", fontSize = 13.sp, color = Color(0xFF475569))
                    if (!c.nextSessionDate.isNullOrBlank()) {
                        Text("الجلسة القادمة: ${c.nextSessionDate}", fontSize = 12.5.sp, color = EmeraldOk)
                    }
                }
            }
        }
    }
}

@Composable
private fun SessionsTasksTab(sessions: List<SessionItem>, tasks: List<TaskItem>) {
    LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        item { Text("الجلسات (${sessions.size})", fontWeight = FontWeight.Bold, color = NavyPrimary) }
        items(sessions) { s ->
            Card(modifier = Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = Color.White)) {
                Column(modifier = Modifier.padding(12.dp)) {
                    Text("${s.sessionDate} ${s.sessionTime ?: ""}", fontWeight = FontWeight.Bold, color = NavyPrimary)
                    Text(s.courtName ?: "محكمة", fontSize = 13.sp, color = Color(0xFF475569))
                    if (!s.decisionSummary.isNullOrBlank()) {
                        Text(s.decisionSummary, fontSize = 12.5.sp)
                    }
                }
            }
        }
        item {
            Spacer(Modifier.height(6.dp))
            Text("المهام والمواعيد القانونية (${tasks.size})", fontWeight = FontWeight.Bold, color = NavyPrimary)
        }
        items(tasks) { t ->
            Card(modifier = Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = Color.White)) {
                Column(modifier = Modifier.padding(12.dp)) {
                    Text(t.title, fontWeight = FontWeight.Bold, color = if (t.isOverdue) Color(0xFFB91C1C) else NavyPrimary)
                    Text("الاستحقاق: ${t.dueDate ?: "غير محدد"} | الحالة: ${t.status}", fontSize = 12.5.sp, color = Color(0xFF475569))
                }
            }
        }
    }
}

@Composable
private fun ScanUploadTab(
    client: SmartLawyerApiClient,
    token: String,
    cases: List<CaseItem>,
    onUploaded: () -> Unit,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var selectedCaseId by remember(cases) { mutableStateOf(cases.firstOrNull()?.id ?: "") }
    var category by remember { mutableStateOf("مستند إثبات") }
    var uploadMsg by remember { mutableStateOf<String?>(null) }
    var uploadErr by remember { mutableStateOf<String?>(null) }
    var uploading by remember { mutableStateOf(false) }
    var pendingPhotoUri by remember { mutableStateOf<Uri?>(null) }

    val categories = listOf("مستند إثبات", "عريضة دعوى", "محضر جلسة", "وكالة", "حكم قضائي", "مذكرة")

    fun sendUri(uri: Uri, fallbackName: String, fallbackMime: String) {
        if (selectedCaseId.isBlank()) {
            uploadErr = "يرجى اختيار قضية أولاً."
            return
        }
        scope.launch {
            uploading = true; uploadErr = null; uploadMsg = null
            try {
                val bytes = context.contentResolver.openInputStream(uri)?.use { it.readBytes() }
                    ?: throw IllegalStateException("تعذر قراءة الملف المختار.")
                val mime = context.contentResolver.getType(uri) ?: fallbackMime
                val name = queryDisplayName(context, uri) ?: fallbackName
                val res = client.uploadDocument(token, selectedCaseId, category, name, mime, bytes)
                uploadMsg = "✓ تم الحفظ في خزنة المكتب ببصمة SHA-256: ${res.sha256Hash.take(14)}..."
                onUploaded()
            } catch (e: Exception) {
                uploadErr = e.message ?: "فشل رفع المستند."
            } finally {
                uploading = false
            }
        }
    }

    val cameraLauncher = rememberLauncherForActivityResult(ActivityResultContracts.TakePicture()) { success ->
        val uri = pendingPhotoUri
        if (success && uri != null) {
            sendUri(uri, "mobile_scan_${System.currentTimeMillis()}.jpg", "image/jpeg")
        }
    }

    val filePickerLauncher = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            sendUri(uri, "mobile_doc_${System.currentTimeMillis()}.pdf", "application/pdf")
        }
    }

    Column(verticalArrangement = Arrangement.spacedBy(12.dp), modifier = Modifier.verticalScroll(rememberScrollState())) {
        Text("التصوير والأرشفة المباشرة إلى كمبيوتر المكتب", fontWeight = FontWeight.Bold, fontSize = 16.sp, color = NavyPrimary)
        if (uploadMsg != null) Text(uploadMsg!!, color = EmeraldOk, fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
        if (uploadErr != null) Text(uploadErr!!, color = Color(0xFFB91C1C), fontWeight = FontWeight.SemiBold, fontSize = 13.sp)

        Text("1) اختر القضية:", fontWeight = FontWeight.SemiBold, fontSize = 13.5.sp)
        if (cases.isEmpty()) {
            Text("لا توجد قضايا متاحة لرفع المستندات إليها.", color = Color(0xFF64748B))
        } else {
            cases.take(8).forEach { c ->
                FilterChip(
                    selected = selectedCaseId == c.id,
                    onClick = { selectedCaseId = c.id },
                    label = { Text("${c.caseNumber} — ${c.title}") },
                )
            }
        }

        Text("2) تصنيف المستند:", fontWeight = FontWeight.SemiBold, fontSize = 13.5.sp)
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            categories.take(3).forEach { cat ->
                FilterChip(selected = category == cat, onClick = { category = cat }, label = { Text(cat) })
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            categories.drop(3).forEach { cat ->
                FilterChip(selected = category == cat, onClick = { category = cat }, label = { Text(cat) })
            }
        }

        Button(
            onClick = {
                val scansDir = File(context.cacheDir, "scans").apply { mkdirs() }
                val photoFile = File(scansDir, "scan_${System.currentTimeMillis()}.jpg")
                val uri = FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", photoFile)
                pendingPhotoUri = uri
                cameraLauncher.launch(uri)
            },
            enabled = !uploading && selectedCaseId.isNotBlank(),
            modifier = Modifier.fillMaxWidth().height(50.dp),
        ) {
            Icon(Icons.Default.AddAPhoto, contentDescription = null)
            Spacer(Modifier.width(8.dp))
            Text(if (uploading) "جارٍ الرفع إلى خزنة المكتب..." else "تصوير مستند بالكاميرا وإرساله فوراً")
        }

        OutlinedButton(
            onClick = { filePickerLauncher.launch(arrayOf("application/pdf", "image/*")) },
            enabled = !uploading && selectedCaseId.isNotBlank(),
            modifier = Modifier.fillMaxWidth().height(48.dp),
        ) {
            Text("اختيار ملف PDF أو صورة من الجوال")
        }
    }
}

@Composable
private fun LegalLibraryTab(laws: List<LegalLibraryDocItem>) {
    if (laws.isEmpty()) {
        Text("لا توجد ملفات قوانين مرفوعة في المكتبة اليمنية بعد.", color = Color(0xFF64748B))
        return
    }
    LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        items(laws) { l ->
            Card(modifier = Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = Color.White)) {
                Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                    Text(l.legislationName, fontWeight = FontWeight.Bold, color = NavyPrimary)
                    Text("${l.lawCategoryLabel ?: "قانون"} | الحالة: ${l.legalStatus}", fontSize = 12.5.sp, color = Color(0xFF475569))
                    Text(l.originalFilename, fontSize = 12.sp, color = EmeraldOk)
                }
            }
        }
    }
}

private fun queryDisplayName(context: Context, uri: Uri): String? {
    return try {
        context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
            if (c.moveToFirst()) c.getString(0) else null
        }
    } catch (_: Exception) {
        null
    }
}
