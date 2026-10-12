package com.ridesaathi.app.core.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.ui.unit.sp
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.ridesaathi.app.core.ui.theme.RideColors
import com.ridesaathi.app.core.ui.theme.RideShapes

/**
 * Secondary action paired with [LargeButton]: a pill outlined in the new palette rather than
 * a stock Material button. Keeps the 56dp minimum touch target used everywhere else.
 */
@Composable
internal fun RideSecondaryButton(
    label: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
    icon: String? = null,
    contentColor: Color = RideColors.Emerald
) {
    OutlinedButton(
        onClick = onClick,
        enabled = enabled,
        shape = RideShapes.medium,
        border = BorderStroke(1.5.dp, RideColors.Border),
        colors = ButtonDefaults.outlinedButtonColors(contentColor = contentColor),
        contentPadding = PaddingValues(horizontal = 20.dp, vertical = 14.dp),
        modifier = modifier.fillMaxWidth().heightIn(min = 56.dp)
    ) {
        if (icon != null) {
            RideIcon(icon, Modifier.size(20.dp), color = LocalContentColor.current)
            Spacer(Modifier.width(10.dp))
        }
        Text(label, style = MaterialTheme.typography.labelLarge, textAlign = TextAlign.Center)
    }
}

/**
 * Single-choice row used by the language step and the Settings language section.
 *
 * The whole row is selectable and a custom check indicator stays visible, so TalkBack
 * announces a radio button and sighted users still see the selection.
 */
@Composable
internal fun RideSelectionCard(
    label: String,
    selected: Boolean,
    onSelect: () -> Unit,
    modifier: Modifier = Modifier,
    subtitle: String = "",
    illustrated: Boolean = false,
    badge: @Composable () -> Unit
) {
    Surface(
        shape = RideShapes.medium,
        color = if (illustrated) (if (selected) Color(0xFFF8FCFA) else Color(0xFFFFFDFC))
            else if (selected) RideColors.Mint.copy(alpha = .15f) else MaterialTheme.colorScheme.surface,
        border = BorderStroke(
            1.dp,
            if (selected) RideColors.SelectedBorder else RideColors.Border
        ),
        modifier = modifier.fillMaxWidth().clip(RideShapes.medium)
    ) {
        Row(
            Modifier
                .fillMaxWidth()
                .heightIn(min = if (illustrated) 64.dp else 72.dp)
                .selectable(selected = selected, role = Role.RadioButton, onClick = onSelect)
                .padding(horizontal = 18.dp, vertical = if (illustrated) 10.dp else 14.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(if (illustrated) 22.dp else 16.dp)
        ) {
            badge()
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(label, style = if (illustrated) MaterialTheme.typography.titleMedium.copy(fontWeight = androidx.compose.ui.text.font.FontWeight.Bold) else MaterialTheme.typography.titleMedium)
                if (subtitle.isNotEmpty()) Text(subtitle, style = MaterialTheme.typography.bodyMedium, color = RideColors.Slate)
            }
            Box(Modifier.size(24.dp).clip(CircleShape)
                .background(if (selected) RideColors.Emerald else Color.Transparent)
                .border(if (selected) 0.dp else 1.5.dp, if (selected) Color.Transparent else RideColors.Slate.copy(alpha = .5f), CircleShape), contentAlignment = Alignment.Center) {
                if (selected) RideIcon("check", Modifier.size(18.dp), Color.White)
            }
        }
    }
}

/** Rounded-square script badge; a distinct tint per row keeps the three options distinguishable. */
@Composable
internal fun RideLanguageBadge(glyph: String, color: Color, illustrated: Boolean = false, latin: Boolean = color == RideColors.Mint) {
    Surface(shape = androidx.compose.foundation.shape.RoundedCornerShape(15.dp), color = color) {
        Box(Modifier.size(if (illustrated) 42.dp else 44.dp), contentAlignment = Alignment.Center) {
            Text(glyph, fontSize = 27.sp, color = if (latin) RideColors.Emerald else Color.White)
        }
    }
}
