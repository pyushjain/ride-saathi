package com.ridesaathi.app.feature.onboarding

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ridesaathi.app.R
import com.ridesaathi.app.core.ui.components.RideSaathiLogo
import com.ridesaathi.app.core.ui.theme.RideColors

/** Native Google sign-in action over the illustrated scene; authentication stays in the controller. */
@Composable
internal fun AuthenticationScreen(word: (String) -> String, onNext: () -> Unit, busy: Boolean = false) {
    val title = word("signInTitle")
    val hint = word("signInHint")
    BoxWithConstraints(Modifier.fillMaxSize().background(RideColors.Cream)) {
        val width = maxWidth
        val density = LocalDensity.current
        val measurer = rememberTextMeasurer()
        val constraints = Constraints(maxWidth = with(density) { (width - 40.dp).roundToPx().coerceAtLeast(1) })
        val titleHeight = measurer.measure(title, MaterialTheme.typography.headlineLarge.copy(fontSize = 36.sp, lineHeight = 39.sp), constraints = constraints).size.height
        val hintHeight = measurer.measure(hint, MaterialTheme.typography.bodyLarge.copy(fontSize = 17.sp, lineHeight = 23.sp), constraints = constraints).size.height
        val headingHeight = with(density) { (titleHeight + hintHeight).toDp() } + 8.dp
        val insets = WindowInsets.safeDrawing
        val safeHeight = maxHeight - with(density) { (insets.getTop(this) + insets.getBottom(this)).toDp() }
        val reflow = density.fontScale > 1.2f || safeHeight < 650.dp || headingHeight > safeHeight * .20f
        if (reflow) {
            Column(Modifier.fillMaxSize().safeDrawingPadding().verticalScroll(rememberScrollState()), horizontalAlignment = Alignment.CenterHorizontally) {
                RideSaathiLogo(Modifier.padding(24.dp))
                SetupHeading(title, hint, Modifier.padding(horizontal = 20.dp), titleSize = 32, bodySize = 17)
                Image(painterResource(R.drawable.google_sign_in_scene), null,
                    Modifier.padding(top = 16.dp).fillMaxWidth().height(width * .85f), contentScale = ContentScale.Crop)
                SignInActions(word, onNext, busy, Modifier.padding(top = 20.dp, bottom = 24.dp))
            }
        } else {
            Image(painterResource(R.drawable.google_sign_in_scene), null, Modifier.matchParentSize(), contentScale = ContentScale.Crop)
            BoxWithConstraints(Modifier.fillMaxSize().safeDrawingPadding()) {
                val height = maxHeight
                RideSaathiLogo(Modifier.align(Alignment.TopCenter).padding(top = height * .09f))
                SetupHeading(title, hint, Modifier.padding(top = height * .18f, start = 20.dp, end = 20.dp), titleSize = 36, bodySize = 17)
                SignInActions(word, onNext, busy, Modifier.align(Alignment.BottomCenter).padding(bottom = height * .035f))
            }
        }
    }
}

@Composable
private fun SignInActions(word: (String) -> String, onNext: () -> Unit, busy: Boolean, modifier: Modifier) {
    Column(modifier.fillMaxWidth().padding(horizontal = 20.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Button(
            onClick = onNext, enabled = !busy, shape = CircleShape,
            modifier = Modifier.fillMaxWidth().heightIn(min = 56.dp),
            colors = ButtonDefaults.buttonColors(containerColor = Color.White, contentColor = RideColors.Navy,
                disabledContainerColor = Color(0xFFF2F4F3), disabledContentColor = RideColors.Slate),
            elevation = ButtonDefaults.buttonElevation(defaultElevation = 4.dp),
            contentPadding = PaddingValues(horizontal = 20.dp, vertical = 14.dp)
        ) {
            if (busy) CircularProgressIndicator(Modifier.size(26.dp), strokeWidth = 2.dp)
            else Image(painterResource(R.drawable.ic_google_g), null, Modifier.size(28.dp))
            Spacer(Modifier.width(16.dp))
            Text(word("signInAction"), Modifier.weight(1f, fill = false), fontSize = 18.sp, lineHeight = 23.sp,
                fontWeight = FontWeight.SemiBold, textAlign = TextAlign.Center)
        }
        Spacer(Modifier.height(10.dp))
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Canvas(Modifier.size(15.dp)) {
                val s = size.width / 24f
                drawArc(RideColors.Slate, 180f, 180f, false, Offset(7*s, 2*s), Size(10*s, 13*s), style = Stroke(2.5f*s))
                drawRoundRect(RideColors.Slate, Offset(4*s, 10*s), Size(16*s, 13*s), CornerRadius(3*s))
                drawCircle(Color.White, 1.7f*s, Offset(12*s, 15*s))
                drawLine(Color.White, Offset(12*s, 15*s), Offset(12*s, 19*s), 2*s)
            }
            Text(word("signInSafety"), fontSize = 12.sp, lineHeight = 17.sp, color = RideColors.Slate, textAlign = TextAlign.Center)
        }
    }
}
