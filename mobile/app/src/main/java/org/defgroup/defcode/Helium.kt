package org.defgroup.defcode

import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

private val frost = Color(0xFFF6FAFB)
private val amber = Color(0xFFFFC447)
private val graphite = Color(0xFF090909)

@Composable
fun Terminal(dark: Boolean, content: @Composable () -> Unit) {
    val scheme = if (dark) darkColorScheme(
        primary = amber, onPrimary = graphite, secondary = Color(0xFF91CEFF),
        surface = Color(0xFF191919), onSurface = frost, background = graphite,
        onBackground = frost, surfaceVariant = Color(0xFF292929), onSurfaceVariant = Color(0xFFB8BBBF),
        outline = Color(0xFF686868), outlineVariant = Color(0xFF424242),
        secondaryContainer = frost, onSecondaryContainer = graphite
    ) else lightColorScheme(primary = Color(0xFF905900), secondary = Color(0xFF175A94),
        surface = Color.White, surfaceVariant = Color(0xFFE6E9EE),
        secondaryContainer = graphite, onSecondaryContainer = Color.White)
    val mono = FontFamily.Monospace
    val type = Typography().let { it.copy(
        bodyLarge = it.bodyLarge.copy(fontFamily = mono, fontSize = 15.sp),
        bodyMedium = it.bodyMedium.copy(fontFamily = mono),
        bodySmall = it.bodySmall.copy(fontFamily = mono),
        labelLarge = it.labelLarge.copy(fontFamily = mono),
        titleLarge = it.titleLarge.copy(fontFamily = mono, fontWeight = FontWeight.Bold)
    ) }
    MaterialTheme(colorScheme = scheme, typography = type,
        shapes = Shapes(small = RoundedCornerShape(5.dp), extraSmall = RoundedCornerShape(5.dp))) {
        val stops = if (dark) listOf(graphite, Color(0xFF262626)) else listOf(Color.White, Color(0xFFF0F2F4))
        CompositionLocalProvider(LocalContentColor provides scheme.onBackground) {
            Box(Modifier.fillMaxSize().background(Brush.verticalGradient(stops)).safeDrawingPadding().imePadding()) {
                content()
            }
        }
    }
}

@Composable
fun Mark(size: Int) {
    Image(painterResource(R.drawable.helium), null, Modifier.size(size.dp).clip(RoundedCornerShape((size / 5).dp)))
}

@Composable
fun Header(page: String, onSelect: (String) -> Unit) {
    Row(Modifier.fillMaxWidth().padding(start = 16.dp, end = 6.dp), verticalAlignment = Alignment.CenterVertically) {
        Mark(24)
        Spacer(Modifier.width(9.dp))
        Text("helium — " + when (page) {
            "Settings" -> "/model"
            "Memory" -> "/memory"
            else -> "~/mobile"
        }, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
        if (page == "Chat") TextButton({ onSelect("Settings") }) { Text("/model") }
        else TextButton({ onSelect("Chat") }) { Text("‹ Чат") }
    }
    HorizontalDivider()
}

@Composable
fun Command(name: String, description: String, action: () -> Unit) {
    Row(Modifier.fillMaxWidth().clickable(onClick = action).heightIn(min = 40.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Text(name, Modifier.width(95.dp), color = MaterialTheme.colorScheme.secondary, fontSize = 14.sp)
        Text(description, Modifier.weight(1f), fontSize = 13.sp, lineHeight = 17.sp)
    }
}

@Composable
fun Welcome() {
    Column(Modifier.fillMaxWidth().padding(vertical = 14.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Mark(92)
        Spacer(Modifier.height(16.dp))
        Text("Helium Code", fontSize = 27.sp, fontWeight = FontWeight.Bold)
        Spacer(Modifier.height(8.dp))
        Text("ИИ-агент для кода", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 13.sp)
    }
}
