package org.defgroup.defcode

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Build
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
        var theme by rememberSaveable { mutableStateOf(prefs.getString("theme", "System").orEmpty()) }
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
        val colors = when {
            Build.VERSION.SDK_INT >= Build.VERSION_CODES.S && dark -> dynamicDarkColorScheme(this)
            Build.VERSION.SDK_INT >= Build.VERSION_CODES.S -> dynamicLightColorScheme(this)
            dark -> darkColorScheme(primary = Color(0xFFC4F364))
            else -> lightColorScheme(primary = Color(0xFF436500))
        }
        MaterialTheme(colorScheme = colors) {
            Scaffold(bottomBar = {
                NavigationBar {
                    for ((name, symbol) in listOf("Chat" to "◉", "Memory" to "≡", "Settings" to "⚙")) {
                        NavigationBarItem(selected = page == name, onClick = { page = name }, icon = { Text(symbol) }, label = { Text(name) })
                    }
                }
            }) { insets ->
                Column(Modifier.fillMaxSize().padding(insets).padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("def·code", style = MaterialTheme.typography.headlineMedium)
                    if (status.isNotBlank()) Text(status, style = MaterialTheme.typography.bodySmall)
                    when (page) {
                        "Settings" -> LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            item {
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    FilterChip(free, { free = true; url = ""; model = "auto"; secret = ""; usage = null }, { Text("Free AI") })
                                    FilterChip(!free, { free = false; url = ""; model = ""; secret = ""; usage = null }, { Text("Own API") })
                                }
                                if (free) {
                                    TextButton({
                                        runCatching {
                                            startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://def-code-join.base44.app/")))
                                        }.onFailure { status = "Could not open the invitation page." }
                                    }) { Text("Get a Free AI invitation") }
                                    Text("After approval, enter your gateway URL and invitation.")
                                }
                                OutlinedTextField(url, { url = it; usage = null }, label = { Text("HTTPS API URL") }, singleLine = true)
                                OutlinedTextField(model, { model = it }, label = { Text("Model ID") }, singleLine = true)
                                OutlinedTextField(secret, { secret = it }, label = { Text(if (free) "Gateway invitation" else "API key") },
                                    singleLine = true, visualTransformation = PasswordVisualTransformation())
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    Button({
                                        try {
                                            val checked = endpoint(url)
                                            require(model.isNotBlank()) { "Enter a model ID." }
                                            if (secret.isNotBlank()) credentials.save("$free|$checked", secret.trim())
                                            secret = ""
                                            prefs.edit().putString("url", checked).putString("model", model)
                                                .putBoolean("free", free).putString("mode", mode).putString("theme", theme).apply()
                                            status = "Settings saved"
                                        } catch (error: Exception) { status = error.message.orEmpty() }
                                    }) { Text("Save") }
                                    TextButton({
                                        runCatching { credentials.remove("$free|${endpoint(url)}") }
                                            .onSuccess { secret = ""; status = "Credential removed" }
                                            .onFailure { status = it.message.orEmpty() }
                                    }) { Text("Forget key") }
                                }
                                Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                    for (choice in listOf("Mini", "Normal", "Pro", "Max")) {
                                        FilterChip(mode == choice, { mode = choice }, { Text(choice) })
                                    }
                                }
                                Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                    for (choice in listOf("Light", "Dark", "System")) {
                                        FilterChip(theme == choice, { theme = choice; prefs.edit().putString("theme", theme).apply() }, { Text(choice) })
                                    }
                                }
                            }
                        }
                        "Memory" -> {
                            OutlinedTextField(notes, { notes = it.take(8000) }, Modifier.fillMaxWidth().weight(1f), label = { Text("Context included with chat requests") })
                            Button({ prefs.edit().putString("notes", notes).apply(); status = "Memory saved" }) { Text("Save memory") }
                        }
                        else -> {
                            if (free && url.isNotBlank()) {
                                TextButton(enabled = api == null, onClick = {
                                    scope.launch {
                                        try { usage = withContext(Dispatchers.IO) { connect().usage() } }
                                        catch (error: Exception) { status = error.message.orEmpty() }
                                    }
                                }) { Text("Refresh limits") }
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
                            LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                items(history) { (role, text) ->
                                    Card { Text(if (role == "user") text else "DefCode\n$text", Modifier.padding(12.dp)) }
                                }
                                if (partial.isNotEmpty()) item { Card { Text(partial, Modifier.padding(12.dp)) } }
                            }
                            OutlinedTextField(prompt, { prompt = it }, Modifier.fillMaxWidth(), label = { Text("Message") })
                            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                TextButton({ file.launch(arrayOf("text/*", "application/json")) }, enabled = api == null) { Text("File") }
                                TextButton({
                                    runCatching { voice.launch(Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                                        .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                                        .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)) }
                                        .onFailure { status = "Speech recognition is unavailable." }
                                }, enabled = api == null) { Text("Mic") }
                                TextButton({ history.clear(); saveHistory(); status = "" }, enabled = api == null) { Text("Clear") }
                                if (api != null) Button({ api?.cancel() }) { Text("Cancel") }
                                else Button(enabled = prompt.isNotBlank() && url.isNotBlank(), onClick = {
                                    val client = try { connect() } catch (error: Exception) {
                                        status = error.message.orEmpty()
                                        return@Button
                                    }
                                    api = client
                                    val text = prompt
                                    val context = buildList {
                                        if (notes.isNotBlank()) add("system" to notes)
                                        addAll(history.takeLast(20))
                                        add("user" to if (attachment.isEmpty()) text else "$text\n\nAttached text:\n$attachment")
                                    }
                                    history += "user" to text
                                    saveHistory()
                                    attachment = ""
                                    prompt = ""
                                    partial = ""
                                    status = "Generating…"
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
                                }) { Text("Send") }
                            }
                        }
                    }
                }
            }
        }
    }
}
