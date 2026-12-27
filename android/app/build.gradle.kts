plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}
android {
    namespace = "org.defgroup.helium"
    compileSdk = 35
    defaultConfig {
        applicationId = "org.defgroup.helium"
        minSdk = 26
        targetSdk = 35
        versionCode = 100
        versionName = "1.0 (Based on OpenCode 2.6.7)"
    }
    // The same page as the desktop GUI.
    sourceSets["main"].assets.srcDir("../../ui")
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}
