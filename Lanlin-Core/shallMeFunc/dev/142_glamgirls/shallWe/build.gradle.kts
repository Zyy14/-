plugins {
    alias(libs.plugins.android.library)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.parcelize)
    alias(libs.plugins.ksp)
    alias(libs.plugins.sqldelight)
}

android {
    namespace = "com.shallwe.module"
    compileSdk = 35

    defaultConfig {
        minSdk = 24
        consumerProguardFiles("consumer-rules.pro")
        buildConfigField("String", "SERVER_URL", "\"https://api.shallwe-app.com\"")
        buildConfigField("String", "SERVER_URL_182", "\"http://192.168.8.182:7777\"")
        buildConfigField("String", "SERVER_URL_183", "\"http://192.168.8.183:7777\"")
        buildConfigField("String", "SERVER_URL_TEST", "\"http://testapi.vila-app.com\"")
        buildConfigField("String", "IM_KEY", "\"krY4c++8xWGjpZwBZpXzAw==\"")
        buildConfigField("String", "IM_KEY_INNER", "\"5UNGLP6UadPePuiQ6Lqzug==\"")
        buildConfigField("String", "IM_KEY_TEST", "\"CjxEI3+VOMUXJY7J5xgnfw==\"")
        buildConfigField(
            "String",
            "NET_PUBLIC_KEY",
            "\"stAD+3/Dz6c7WP9266NB2fLiEJ5FFE1zsi4xo6hu1fRJaZF1bPaTuky6kyjXP4eHvKqLobJVB9RI3CKPc0AKy/8Su+VBwTf0A07HloKeb90l7kcsoVfXIK0GwthVdkL1BZgjg0ThOnxqc8UhkKU9jAQ8FXhvLrmKtDFP6z9QezkEn08WZ64HYAUCEVxZkf4iXryurfLdhUppdcXzXtd008yExZLU422WmTcEI9leB3EA7RqR7HSzAB5B01bIM831Moemt8ZGTpcCeH11NQ5VQxTaxelWBr/EwDvBQRDjGx8=\"",
        )
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
    }
    kotlinOptions {
        jvmTarget = "11"
    }
}

sqldelight {
    databases {
        create("SwDatabase") {
            packageName.set("com.shallwe.data.db")
        }
    }
}

dependencies {
    implementation(platform(libs.compose.bom))
    implementation(libs.compose.ui)
    implementation(libs.compose.foundation)
    implementation(libs.compose.animation)
    implementation(libs.activity.compose)
    implementation(libs.appcompat)
    debugImplementation(libs.compose.ui.tooling)

    implementation(libs.kotlin.inject.runtime)
    ksp(libs.kotlin.inject.compiler)
    implementation(libs.compose.material3)
    implementation(libs.sqldelight.android)

    implementation(libs.retrofit)
    implementation(libs.retrofit.moshi)
    implementation(libs.okhttp)
    implementation(libs.okhttp.logging)
    implementation(libs.moshi)
    ksp(libs.moshi.codegen)
    implementation(libs.coroutines.android)
    implementation(libs.coil.compose)
    implementation(libs.billing)
    implementation(libs.rong.im)
    implementation(libs.oss)
}
