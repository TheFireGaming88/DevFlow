plugins {
    id("com.android.application")
}

android {
    namespace = "io.github.thefiregaming88.devflow"
    compileSdk { version = release(37) { minorApiLevel = 2 } }

    defaultConfig {
        applicationId = "io.github.thefiregaming88.devflow"
        minSdk = 26
        targetSdk = 37
        versionCode = 10100
        versionName = "1.1.0"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }
    buildFeatures { buildConfig = true }
    buildTypes {
        // The release APK leaves the build unsigned: sign.sh signs it with the owner's key.
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    // The fake relay serves the JVM tests and the tests on a phone.
    sourceSets {
        getByName("test") { kotlin.directories += "src/sharedTest/kotlin" }
        getByName("androidTest") { kotlin.directories += "src/sharedTest/kotlin" }
    }
}

dependencies {
    implementation("com.journeyapps:zxing-android-embedded:4.3.0")

    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20261213") // Android has it built in, the JVM does not
    androidTestImplementation("androidx.test:runner:1.7.0")
    androidTestImplementation("androidx.test.ext:junit:1.3.0")
    androidTestImplementation("androidx.test.uiautomator:uiautomator:2.4.1")
}
