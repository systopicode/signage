import java.security.MessageDigest
import java.util.Base64
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate

plugins {
    id("com.android.application") version "8.13.2"
    id("org.jetbrains.kotlin.android") version "2.2.21"
}

val approvalKey = providers.gradleProperty("fluxoApprovalKey").orElse("").get()

android {
    namespace = "systems.fluxo.player"
    buildFeatures { buildConfig = true }
    require(approvalKey.isEmpty() || (approvalKey.matches(Regex("[a-f0-9]{64}")) && approvalKey.any { it != '0' }))
    compileSdk = 36

    defaultConfig {
        applicationId = "systems.fluxo.player"
        buildConfigField("String", "APPROVAL_KEY", "\"$approvalKey\"")
        minSdk = 28
        targetSdk = 36
        versionCode = 82
        versionName = "0.1.81"
        resValue("string", "configured_site_host", providers.gradleProperty("fluxoSiteHost").orElse("").get())
    }

    buildTypes {
        debug {
            applicationIdSuffix = ".debug"
            versionNameSuffix = "-debug"
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

dependencies {
    implementation("com.google.crypto.tink:tink-android:1.24.0")
    testImplementation("junit:junit:4.13.2")
    implementation("org.nanohttpd:nanohttpd:2.3.1")
    implementation("androidx.webkit:webkit:1.14.0")
}

kotlin.compilerOptions.jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)

// A managed site's private CA is trusted only for its configured HTTPS host.
val siteHost = providers.gradleProperty("fluxoSiteHost")
val siteCa = providers.gradleProperty("fluxoSiteCa")
val importOnly = providers.gradleProperty("fluxoSiteImport").orElse("false").get().toBooleanStrict()
if (importOnly && !siteCa.isPresent) throw GradleException("Import requires a verified site CA and host.")
if (siteHost.isPresent != siteCa.isPresent) {
    throw GradleException("Set both fluxoSiteHost and fluxoSiteCa for a site-specific release.")
}
if (approvalKey.isNotEmpty() && !siteCa.isPresent) throw GradleException("A project key requires the site CA and host.")
if (siteCa.isPresent) {
    if (approvalKey.isEmpty()) throw GradleException("Provide the project's public approval key with -PfluxoApprovalKey.")
    val hostname = siteHost.get().lowercase()
    val dnsName = Regex("(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\\.)*[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?")
    if (hostname.length > 253 || !dnsName.matches(hostname)) {
        throw GradleException("fluxoSiteHost must be the exact DNS name used in the Player URL.")
    }
    val certificateFile = file(siteCa.get())
    val generated = layout.buildDirectory.dir("generated/fluxo-site-ca/release-res")
    val assetsDir = layout.buildDirectory.dir("generated/fluxo-site-ca/release-assets")
    val prepareSiteTrust = tasks.register("prepareSiteTrust") {
        inputs.property("hostname", hostname)
        inputs.property("approvalKey", approvalKey)
        inputs.property("importOnly", importOnly)
        inputs.file(certificateFile)
        outputs.dir(generated)
        outputs.dir(assetsDir)
        doLast {
            val certificate = certificateFile.inputStream().use {
                CertificateFactory.getInstance("X.509").generateCertificate(it) as X509Certificate
            }
            certificate.checkValidity()
            if (certificate.basicConstraints < 0 || certificate.keyUsage?.getOrNull(5) == false) {
                throw GradleException("fluxoSiteCa must be a CA certificate.")
            }

            val resources = generated.get().asFile
            resources.resolve("raw").mkdirs()
            resources.resolve("xml").mkdirs()
            val raw = resources.resolve("raw/fluxo_site_ca.der")
            val hash = assetsDir.get().asFile.resolve("site-import.txt")
            hash.parentFile.mkdirs()
            hash.parentFile.resolve("approval-key.txt").writeText(approvalKey)
            val digest = MessageDigest.getInstance("SHA-256")
            val siteIdentity = "$hostname " + digest.digest(certificate.encoded).joinToString("") { "%02x".format(it) }
            val bundled = hash.parentFile.resolve("site-bundled.txt")
            val anchor = if (importOnly) {
                raw.delete()
                bundled.delete()
                hash.writeText(siteIdentity)
                "user"
            } else {
                hash.delete()
                bundled.writeText(siteIdentity)
                raw.writeBytes(certificate.encoded)
                "@raw/fluxo_site_ca"
            }
            val pin = Base64.getEncoder().encodeToString(digest.digest(certificate.publicKey.encoded))
            val pins = if (importOnly) """<pin-set><pin digest="SHA-256">$pin</pin></pin-set>""" else ""
            resources.resolve("xml/network_security.xml").writeText("""
                <?xml version="1.0" encoding="utf-8"?>
                <network-security-config>
                    <base-config cleartextTrafficPermitted="false" />
                    <domain-config>
                        <domain includeSubdomains="false">$hostname</domain>
                        <trust-anchors>
                            ${if (importOnly) "" else """<certificates src="system" />"""}
                            <certificates src="$anchor" />
                        </trust-anchors>
                        $pins
                    </domain-config>
                </network-security-config>
            """.trimIndent() + "\n")
        }
    }
    android.sourceSets.named("release") {
        res.srcDir(generated)
        assets.srcDir(assetsDir)
    }
    tasks.matching { it.name == "preReleaseBuild" }.configureEach { dependsOn(prepareSiteTrust) }
}

// The CMS loader is the single source of artwork for both PLAYER packages.
val screenDir = layout.buildDirectory.dir("generated/fluxo-screen")
val screenStyle = tasks.register("generateFluxoScreen") {
    val loader = rootProject.file("../public/player/index.html")
    inputs.file(loader)
    outputs.dir(screenDir)
    doLast {
        val style = loader.readText().substringAfter("<style>", "").substringBefore("</style>")
        check("signage-notice" in style && "signage-identify" in style)
        val output = screenDir.get().file("screen.css").asFile
        output.parentFile.mkdirs()
        output.writeText(style)
    }
}
android.sourceSets.getByName("main").assets.srcDir(screenDir)
tasks.named("preBuild").configure { dependsOn(screenStyle) }
