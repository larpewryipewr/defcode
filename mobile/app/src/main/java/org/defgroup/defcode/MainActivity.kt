package org.defgroup.defcode

import android.app.Activity
import android.content.Intent
import android.net.Uri
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.*
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.ui.Alignment
import androidx.compose.ui.unit.sp
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.shape.RoundedCornerShape
import android.os.Bundle
import android.speech.RecognizerIntent
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { App() }
    }

    @Composable
    private fun App() {
        val prefs = remember { getSharedPreferences("defcode", MODE_PRIVATE) }
        val credentials = remember { Credentials(this) }
        val scope = rememberCoroutineScope()
        var page by rememberSaveable { mutableStateOf("Chat") }
        var free by rememberSaveable { mutableStateOf(prefs.getBoolean("free", true)) }
        var url by rememberSaveable { mutableStateOf(prefs.getString("url", "").orEmpty()) }
        var model by rememberSaveable { mutableStateOf(prefs.getString("model", "auto").orEmpty()) }
        var mode by rememberSaveable { mutableStateOf(prefs.getString("mode", "Normal").orEmpty()) }
        var theme by rememberSaveable { mutableStateOf(prefs.getString("theme", "Dark").orEmpty()) }
        var secret by remember { mutableStateOf("") }
        var prompt by rememberSaveable { mutableStateOf("") }
        var notes by rememberSaveable { mutableStateOf(prefs.getString("notes", "").orEmpty()) }
        var attachment by remember { mutableStateOf("") }
        var status by remember { mutableStateOf("") }
        var partial by remember { mutableStateOf("") }
        var usage by remember { mutableStateOf<JSONObject?>(null) }
        var api by remember { mutableStateOf<Api?>(null) }
        val history = remember {
            mutableStateListOf<Pair<String, String>>().also { list ->
                val rows = runCatching { JSONArray(prefs.getString("history", "[]")) }.getOrDefault(JSONArray())
                for (index in 0 until rows.length()) {
                    val item = rows.optJSONArray(index) ?: continue
                    list += item.optString(0) to item.optString(1)
                }
            }
        }
        fun saveHistory() {
            val rows = JSONArray()
            history.takeLast(40).forEach { (role, text) -> rows.put(JSONArray().put(role).put(text)) }
            prefs.edit().putString("history", rows.toString()).apply()
        }
        fun connect(): Api {
            val clean = endpoint(url)
            return Api(clean, credentials.get("$free|$clean"), free)
        }
        DisposableEffect(Unit) { onDispose { api?.cancel() } }

        val file = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
            if (uri != null) {
                scope.launch {
                    try {
                        attachment = withContext(Dispatchers.IO) {
                            contentResolver.openInputStream(uri)?.use { input ->
                                val bytes = input.readBounded(32_769)
                                require(bytes.size <= 32_768) { "Text files are limited to 32 KiB." }
                                bytes.decodeToString(throwOnInvalidSequence = true)
                            } ?: error("Cannot open file.")
                        }
                        status = "Text file attached"
                    } catch (error: Exception) { status = error.message.orEmpty() }
                }
            }
        }
        val voice = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
            if (result.resultCode == Activity.RESULT_OK) {
                result.data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()?.let { prompt += it }
            }
        }
        val dark = theme == "Dark" || theme == "System" && isSystemInDarkTheme()
        var plan by rememberSaveable { mutableStateOf(false) }
        var expanded by rememberSaveable { mutableStateOf(false) }
        val menu = expanded || prompt == "/"
        fun closeMenu() { expanded = false; if (prompt == "/") prompt = "" }
        fun navigate(next: String) {
            closeMenu()
            if (page == "Settings" && next != page) {
                secret = ""
                free = prefs.getBoolean("free", true)
                url = prefs.getString("url", "").orEmpty()
                model = prefs.getString("model", "auto").orEmpty()
                mode = prefs.getString("mode", "Normal").orEmpty()
            }
            page = next
        }
        BackHandler(page != "Chat" || menu) { navigate("Chat") }
        val pick = { file.launch(arrayOf("text/*", "application/json")); closeMenu() }
        val listState = rememberLazyListState()
        LaunchedEffect(history.size, partial, page, menu) {
            if (page == "Chat" && !menu && history.isNotEmpty())
                listState.scrollToItem(history.lastIndex + if (partial.isNotEmpty()) 1 else 0, Int.MAX_VALUE / 4)
        }
        Terminal(dark) {
            Column(Modifier.fillMaxSize()) {
                Header(page, ::navigate)
                Column(Modifier.weight(1f).fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    if (status.isNotBlank()) Text(status, style = MaterialTheme.typography.bodySmall,
                        maxLines = 3, overflow = TextOverflow.Ellipsis, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    when (page) {
                        "Settings" -> LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            item {
                                Text("Провайдер и модель", style = MaterialTheme.typography.titleLarge)
                                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    FilterChip(free, { free = true; url = ""; model = "auto"; secret = ""; usage = null }, { Text("Free AI") })
                                    FilterChip(!free, { free = false; url = ""; model = ""; secret = ""; usage = null }, { Text("Свой API") })
                                }
                                if (!free) {
                                    Text("Быстрый выбор · OpenAI API", style = MaterialTheme.typography.bodySmall)
                                    Row(Modifier.horizontalScroll(rememberScrollState())) {
                                        for ((title, address) in listOf(
                                            "OpenAI" to "https://api.openai.com/v1",
                                            "OpenRouter" to "https://openrouter.ai/api/v1",
                                            "DeepSeek" to "https://api.deepseek.com",
                                            "Gemini" to "https://generativelanguage.googleapis.com/v1beta/openai",
                                            "Kimi" to "https://api.moonshot.ai/v1"
                                        )) TextButton({ url = address; model = ""; secret = "" }) { Text(title) }
                                    }
                                }
                                if (free) {
                                    TextButton({
                                        runCatching {
                                            startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://def-code-join.base44.app/")))
                                        }.onFailure { status = "Could not open the invitation page." }
                                    }) { Text("Получить приглашение") }
                                    Text("Введите адрес шлюза и приглашение.")
                                }
                                OutlinedTextField(url, { url = it; secret = ""; usage = null }, Modifier.fillMaxWidth(), label = { Text("HTTPS API URL") }, singleLine = true)
                                OutlinedTextField(model, { model = it }, Modifier.fillMaxWidth(), label = { Text("Model ID") }, singleLine = true)
                                OutlinedTextField(secret, { secret = it }, Modifier.fillMaxWidth(), label = { Text(if (free) "Gateway invitation" else "API key") },
                                    singleLine = true, visualTransformation = PasswordVisualTransformation())
                                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    Button({
                                        try {
                                            val checked = endpoint(url)
                                            require(model.isNotBlank()) { "Enter a model ID." }
                                            if (secret.isNotBlank()) credentials.save("$free|$checked", secret.trim())
                                            secret = ""
                                            prefs.edit().putString("url", checked).putString("model", model)
                                                .putBoolean("free", free).putString("mode", mode).putString("theme", theme).apply()
                                            status = "Настройки сохранены"; page = "Chat"
                                        } catch (error: Exception) { status = error.message.orEmpty() }
                                    }) { Text("Сохранить") }
                                    TextButton({
                                        runCatching { credentials.remove("$free|${endpoint(url)}") }
                                            .onSuccess { secret = ""; status = "Credential removed" }
                                            .onFailure { status = it.message.orEmpty() }
                                    }) { Text("Удалить ключ") }
                                }
                                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                    for (choice in listOf("Mini", "Normal", "Pro", "Max")) {
                                        FilterChip(mode == choice, { mode = choice }, { Text(when(choice) { "Dark" -> "Графит"; "Light" -> "Светлая"; "System" -> "Системная"; else -> choice }) })
                                    }
                                }
                                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                    for (choice in listOf("Light", "Dark", "System")) {
                                        FilterChip(theme == choice, { theme = choice; prefs.edit().putString("theme", theme).apply() }, { Text(when(choice) { "Dark" -> "Графит"; "Light" -> "Светлая"; "System" -> "Системная"; else -> choice }) })
                                    }
                                }
                            }
                        }
                        "Memory" -> {
                            OutlinedTextField(notes, { notes = it.take(8000) }, Modifier.fillMaxWidth().weight(1f), label = { Text("Контекст для каждого запроса") })
                            Button({ prefs.edit().putString("notes", notes).apply(); status = "Контекст сохранён" }) { Text("Сохранить контекст") }
                        }
                        else -> {
                            if (menu) {
                                Column(Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState())) {
                                    Text("Команды", color = MaterialTheme.colorScheme.primary)
                                    Command("/model", "Модель и подключение") { navigate("Settings") }
                                    Command("/memory", "Память проекта") { navigate("Memory") }
                                    Command("/plan", if (plan) "Вернуться к сборке" else "Составить план") { plan = !plan; closeMenu() }
                                    Command("@файл", "Добавить в контекст", pick)
                                    if (api == null && history.isNotEmpty()) Command("/clear", "Очистить чат") {
                                        history.clear(); saveHistory(); status = ""; closeMenu()
                                    }
                                    if (free && url.isNotBlank() && menu) {
                                        TextButton(enabled = api == null, onClick = {
                                            scope.launch {
                                                try { usage = withContext(Dispatchers.IO) { connect().usage() } }
                                                catch (error: Exception) { status = error.message.orEmpty() }
                                            }
                                        }) { Text("Обновить лимиты") }
                                        for ((key, title) in listOf("five_hours" to "5 hours", "week" to "Week")) {
                                            usage?.optJSONObject(key)?.let { quota ->
                                                val limit = quota.optLong("limit", 1).coerceAtLeast(1)
                                                val used = quota.optLong("used")
                                                val seconds = (quota.optLong("reset_at") - System.currentTimeMillis() / 1000).coerceAtLeast(0)
                                                Text("$title · ${100 * used / limit}% · ${quota.optLong("remaining")} left · resets in ${seconds / 3600}h ${seconds / 60 % 60}m")
                                                LinearProgressIndicator(progress = { (used.toFloat() / limit).coerceIn(0f, 1f) })
                                            }
                                        }
                                    }
                                }
                            } else if (history.isEmpty()) {
                                // Some Android versions resize the window before Compose sees IME insets.
                                // Reserve room for the composer first and fit the welcome view to what remains.
                                BoxWithConstraints(Modifier.weight(1f).fillMaxWidth()) {
                                    val available = maxHeight
                                    Column(Modifier.fillMaxSize(), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                        Box(Modifier.weight(1f).fillMaxWidth(), contentAlignment = Alignment.Center) {
                                            when {
                                                available >= 218.dp -> Welcome()
                                                available >= 66.dp -> Row(verticalAlignment = Alignment.CenterVertically) {
                                                    Mark(38)
                                                    Spacer(Modifier.width(10.dp))
                                                    Text("Helium Code", style = MaterialTheme.typography.titleLarge)
                                                }
                                                else -> Unit
                                            }
                                        }
                                        if (available >= 365.dp) {
                                            Command("/model", "Выбрать модель") { navigate("Settings") }
                                            Command("/memory", "Настроить память") { navigate("Memory") }
                                            Command("@файл", "Добавить в контекст", pick)
                                        }
                                    }
                                }
                            } else LazyColumn(Modifier.weight(1f), state = listState,
                                verticalArrangement = Arrangement.spacedBy(12.dp)) {
                                items(history) { (role, text) ->
                                    val user = role == "user"
                                    SelectionContainer {
                                        Text(if (user) "❯ $text" else "● $text",
                                            Modifier.fillMaxWidth().background(if (user) MaterialTheme.colorScheme.surfaceVariant
                                                else Color.Transparent, RoundedCornerShape(5.dp)).padding(10.dp), fontSize = 14.sp)
                                    }
                                }
                                if (partial.isNotEmpty()) item { Text("● $partial", Modifier.padding(10.dp), fontSize = 14.sp) }
                            }
                            if (attachment.isNotEmpty()) TextButton({ attachment = ""; status = "" }) {
                                Text("× Файл · ${attachment.length} симв.")
                            }
                            Row(Modifier.fillMaxWidth().border(1.dp, MaterialTheme.colorScheme.outline, RoundedCornerShape(6.dp))
                                .padding(horizontal = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                                Text("❯", color = MaterialTheme.colorScheme.primary)
                                TextField(prompt, { prompt = it; expanded = false }, Modifier.weight(1f),
                                    maxLines = 4, placeholder = { Text("Что сделаем?") }, colors = TextFieldDefaults.colors(
                                        unfocusedContainerColor = Color.Transparent, focusedContainerColor = Color.Transparent,
                                        unfocusedIndicatorColor = Color.Transparent, focusedIndicatorColor = Color.Transparent))
                                if (api != null) TextButton({ api?.cancel() }) { Text("Стоп") }
                                else Button(contentPadding = PaddingValues(0.dp), modifier = Modifier.size(40.dp),
                                    shape = RoundedCornerShape(5.dp), enabled = prompt.isNotBlank(), onClick = {
                                    when (prompt.trim()) {
                                        "/" -> { closeMenu(); return@Button }
                                        "/model", "/connect" -> { navigate("Settings"); prompt = ""; return@Button }
                                        "/memory" -> { navigate("Memory"); prompt = ""; return@Button }
                                        "/plan" -> { plan = !plan; prompt = ""; return@Button }
                                        "@файл", "/attach" -> { pick(); prompt = ""; return@Button }
                                    }
                                    if (url.isBlank()) { navigate("Settings"); return@Button }
                                    closeMenu()
                                    val client = try { connect() } catch (error: Exception) {
                                        status = error.message.orEmpty()
                                        return@Button
                                    }
                                    api = client
                                    val text = prompt
                                    val context = buildList {
                                        if (plan) add("system" to "Only provide a step-by-step plan. Do not make changes.")
                                        if (notes.isNotBlank()) add("system" to notes)
                                        addAll(history.takeLast(20))
                                        add("user" to if (attachment.isEmpty()) text else "$text\n\nAttached text:\n$attachment")
                                    }
                                    history += "user" to text
                                    saveHistory()
                                    attachment = ""
                                    prompt = ""
                                    partial = ""
                                    status = "❄ Охлаждаю идеи…"
                                    val selectedModel = model
                                    val max = mapOf("Mini" to 512, "Normal" to 2048, "Pro" to 4096, "Max" to 8192).getValue(mode)
                                    scope.launch {
                                        val started = System.nanoTime()
                                        try {
                                            val tokens = withContext(Dispatchers.IO) {
                                                client.chat(selectedModel, context, max) { delta ->
                                                    runOnUiThread { if (api === client) partial += delta }
                                                }
                                            }
                                            status = "${(System.nanoTime() - started) / 1_000_000} ms $tokens"
                                        } catch (error: Exception) {
                                            status = error.message.orEmpty()
                                        } finally {
                                            if (partial.isNotEmpty()) history += "assistant" to partial
                                            partial = ""
                                            saveHistory()
                                            api = null
                                        }
                                    }
                                }) { Text("↑", fontSize = 21.sp) }
                            }
                            Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                                verticalAlignment = Alignment.CenterVertically) {
                                TextButton({ plan = !plan }) { Text(if (plan) "◇ План" else "● Сборка") }
                                TextButton({ if (menu) closeMenu() else expanded = true }) { Text(if (menu) "× Закрыть" else "/ Меню") }
                                TextButton(pick, enabled = api == null) { Text("Файл") }
                                TextButton({
                                    runCatching { voice.launch(Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                                        .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                                        .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)) }
                                        .onFailure { status = "Speech recognition is unavailable." }
                                }, enabled = api == null) { Text("Голос") }
                            }
                            HorizontalDivider()
                            Text("[${if (url.isBlank()) "модель" else model}]  ·  $mode  ·  ${history.size} сообщ.",
                                Modifier.clickable { navigate("Settings") }.fillMaxWidth().padding(vertical = 4.dp),
                                maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                    }
                }
            }
        }
    }
}
