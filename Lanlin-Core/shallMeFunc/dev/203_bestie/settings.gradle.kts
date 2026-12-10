pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
        maven("https://maven.rongcloud.cn/repository/maven-releases/")
    }
}

rootProject.name = "ShallWeFunction"
include(":app")
include(":feature:bestie:api")
include(":feature:bestie:impl")
