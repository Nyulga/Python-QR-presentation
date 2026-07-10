plugins {
  id("com.android.application")
  id("org.jetbrains.kotlin.android")
}

val releaseApiBaseUrl = providers.gradleProperty("APSYS_RELEASE_API_BASE_URL")
  .orElse("https://qr.example.com/")
// Adresse du serveur intranet (NAS) fournie au build via la propriete Gradle
// -PAPSYS_INTRANET_API_BASE_URL=http://<adresse-reelle>:8000/ (ne pas versionner l'adresse reelle).
// La valeur par defaut ci-dessous est un simple placeholder pour le depot public.
val intranetApiBaseUrl = providers.gradleProperty("APSYS_INTRANET_API_BASE_URL")
  .orElse("http://192.168.0.10:8000/")

android {
  namespace = "com.apsystech.qrscanner"
  compileSdk = 35

  defaultConfig {
    applicationId = "com.apsystech.qrscanner"
    minSdk = 23
    targetSdk = 35
    versionCode = 101
    versionName = "1.1.0"
  }

  buildFeatures {
    buildConfig = true
  }

  buildTypes {
    debug {
      isDebuggable = true
      buildConfigField("String", "API_BASE_URL", "\"${intranetApiBaseUrl.get()}\"")
      buildConfigField("String", "BUILD_CHANNEL", "\"debug\"")
      buildConfigField("Boolean", "OFFLINE_DEMO", "false")
      manifestPlaceholders["cleartextTrafficPermitted"] = "true"
    }
    release {
      isDebuggable = false
      isMinifyEnabled = true
      isShrinkResources = true
      buildConfigField("String", "API_BASE_URL", "\"${releaseApiBaseUrl.get()}\"")
      buildConfigField("String", "BUILD_CHANNEL", "\"release\"")
      buildConfigField("Boolean", "OFFLINE_DEMO", "false")
      manifestPlaceholders["cleartextTrafficPermitted"] = "false"
      proguardFiles(
        getDefaultProguardFile("proguard-android-optimize.txt"),
        "proguard-rules.pro"
      )
    }
    create("ultraDebug") {
      initWith(getByName("debug"))
      matchingFallbacks += listOf("debug")
      applicationIdSuffix = ".ultradebug"
      versionNameSuffix = "-ultra-debug"
      isDebuggable = true
      buildConfigField("String", "API_BASE_URL", "\"http://127.0.0.1:8000/\"")
      buildConfigField("String", "BUILD_CHANNEL", "\"ultraDebug\"")
      buildConfigField("Boolean", "OFFLINE_DEMO", "true")
      manifestPlaceholders["cleartextTrafficPermitted"] = "true"
    }
    create("intranetRelease") {
      initWith(getByName("release"))
      matchingFallbacks += listOf("release")
      isDebuggable = false
      isMinifyEnabled = false
      isShrinkResources = false
      signingConfig = signingConfigs.getByName("debug")
      buildConfigField("String", "API_BASE_URL", "\"${intranetApiBaseUrl.get()}\"")
      buildConfigField("String", "BUILD_CHANNEL", "\"intranetRelease\"")
      buildConfigField("Boolean", "OFFLINE_DEMO", "false")
      manifestPlaceholders["cleartextTrafficPermitted"] = "true"
    }
  }

  compileOptions {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
  }

  kotlinOptions {
    jvmTarget = "17"
  }
}

dependencies {
  implementation("androidx.core:core-ktx:1.15.0")
  implementation("androidx.appcompat:appcompat:1.7.0")
  implementation("androidx.activity:activity-ktx:1.10.1")
  implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.7")
  implementation("androidx.constraintlayout:constraintlayout:2.2.1")
  implementation("com.google.android.material:material:1.12.0")

  implementation("androidx.camera:camera-camera2:1.5.3")
  implementation("androidx.camera:camera-lifecycle:1.5.3")
  implementation("androidx.camera:camera-view:1.5.3")

  implementation("com.google.mlkit:barcode-scanning:17.3.0")
  implementation("com.google.android.gms:play-services-code-scanner:16.1.0")

  implementation("com.squareup.okhttp3:okhttp:4.12.0")
  implementation("com.squareup.okhttp3:okhttp-urlconnection:4.12.0")
  implementation("com.squareup.okhttp3:logging-interceptor:4.12.0")
  implementation("com.squareup.retrofit2:retrofit:2.11.0")
  implementation("com.squareup.retrofit2:converter-gson:2.11.0")

  // M21 : filet de tests JVM purs (builders de payload, formats, logique de scan).
  // JUnit 4 : classe de test JVM standard, sans dependance Android/Retrofit.
  testImplementation("junit:junit:4.13.2")
}
