import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.chaquo.python")
}

// A chave de assinatura fica fora do repositório: ~/.pokeoverlay/assinatura.properties
val chave = Properties().apply {
    val f = File(System.getProperty("user.home"), ".pokeoverlay/assinatura.properties")
    if (f.exists()) f.inputStream().use { load(it) }
}

android {
    namespace = "com.pokeoverlay"
    compileSdk = 36
    buildToolsVersion = "36.1.0"
    defaultConfig {
        applicationId = "io.github.mjoliveir.pokeoverlay"
        minSdk = 26
        targetSdk = 35
        versionCode = 1
        versionName = "1.0.0"
        ndk {
            // -Pemulador: a mesma montagem, para testar no computador
            abiFilters += if (project.hasProperty("emulador")) "x86_64" else "arm64-v8a"
        }
    }
    signingConfigs {
        if (chave.containsKey("arquivo")) create("lancamento") {
            storeFile = file(chave.getProperty("arquivo"))
            storePassword = chave.getProperty("senha")
            keyAlias = chave.getProperty("nome")
            keyPassword = chave.getProperty("senha")
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.findByName("lancamento")
        }
    }
    buildFeatures { buildConfig = true }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
    kotlinOptions { jvmTarget = "17" }
    lint { checkReleaseBuilds = false }
}

// O leitor de tela, as regras e os dados são os mesmos do computador.
val nucleo = tasks.register<Sync>("copiarNucleo") {
    from("../../pokeoverlay") {
        into("pokeoverlay")
        include("__init__.py", "pokedb.py", "vision.py", "batalha.py", "guia.py", "tier.py", "texto.py", "parecido.py", "movel.py",
                "seed/*.json", "system/__init__.py", "system/android.py")
    }
    into(layout.buildDirectory.dir("nucleo"))
}

chaquopy {
    defaultConfig {
        version = "3.12"
        pip { install("numpy"); install("pillow"); install("lxml"); install("beautifulsoup4") }
        extractPackages("pokeoverlay")
    }
    sourceSets { getByName("main") { srcDir(layout.buildDirectory.dir("nucleo")) } }
}
tasks.configureEach { if (name.startsWith("merge") && name.endsWith("PythonSources")) dependsOn(nucleo) }

dependencies { implementation("com.google.mlkit:text-recognition:16.0.1") }
