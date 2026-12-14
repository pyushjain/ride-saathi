plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

android {
    namespace = "com.ridesaathi.app"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.ridesaathi.app"
        minSdk = 26
        targetSdk = 35
        versionCode = 2
        versionName = "0.1.0"
        testInstrumentationRunner = "com.ridesaathi.app.PilotTestRunner"
    }
    buildTypes {
        // A separate install for family testing. QA tests only clear the .qa app.
        create("pilot") {
            initWith(getByName("release"))
            applicationIdSuffix = ".pilot"
            signingConfig = signingConfigs.getByName("debug")
            matchingFallbacks += listOf("release")
        }
        create("qa") {
            initWith(getByName("debug"))
            applicationIdSuffix = ".qa"
            matchingFallbacks += listOf("debug")
        }
    }
    testBuildType = "qa"
    buildFeatures { compose = true }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

kotlin {
    compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) }
}

dependencies {
  implementation(platform("androidx.compose:compose-bom:2025.05.00"))
  implementation("androidx.activity:activity-compose:1.10.1")
  implementation("androidx.compose.material3:material3")
  implementation("androidx.compose.animation:animation")
  implementation("androidx.compose.ui:ui")
  debugImplementation("androidx.compose.ui:ui-tooling-preview")
  implementation("com.google.android.gms:play-services-location:21.3.0")
  debugImplementation("androidx.compose.ui:ui-tooling")
  // Play services otherwise brings Fragment 1.1, incompatible with Activity Result APIs.
  implementation("androidx.fragment:fragment:1.8.9")
  testImplementation("junit:junit:4.13.2")
  testImplementation("org.json:json:20240303")
  androidTestImplementation("androidx.test.ext:junit:1.2.1")
  androidTestImplementation("androidx.test:runner:1.6.2")
  androidTestImplementation(platform("androidx.compose:compose-bom:2025.05.00"))
  androidTestImplementation("androidx.compose.ui:ui-test-junit4")
}
