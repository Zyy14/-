plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
}

android {
    namespace = "com.shallwe"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.shallwe.function"
        minSdk = 24
        targetSdk = 35
        versionCode = 1
        versionName = "1.0.0"
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
    }
    kotlinOptions {
        jvmTarget = "11"
    }
}

dependencies {
    implementation(project(":feature:whispr:api"))
    implementation(project(":feature:whispr:impl"))
    implementation(libs.activity.compose)
    implementation(libs.appcompat)
}
