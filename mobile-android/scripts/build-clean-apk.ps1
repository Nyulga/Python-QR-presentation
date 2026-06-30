<#
Role : build Android propre et reproductible pour l'APK Innled QR.
Couche : outillage local, sans secret et sans deploiement.
Ce script nettoie les artefacts Gradle puis construit une ou plusieurs variantes APK.
#>
param(
  [ValidateSet("debug", "ultraDebug", "intranetRelease", "release", "all")]
  [string]$Variant = "intranetRelease",

  [switch]$Offline,

  [string]$ReleaseApiBaseUrl = "",

  [string]$IntranetApiBaseUrl = ""
)

$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
Push-Location $projectRoot
try {
  $baseArgs = @("--no-daemon")
  if ($Offline) {
    $baseArgs += "--offline"
  }

  Write-Host "[APK] Nettoyage Gradle..."
  & .\gradlew.bat @baseArgs clean
  if ($LASTEXITCODE -ne 0) {
    throw "Gradle clean a echoue avec le code $LASTEXITCODE."
  }

  $tasks = switch ($Variant) {
    "debug" { @("assembleDebug") }
    "ultraDebug" { @("assembleUltraDebug") }
    "intranetRelease" { @("assembleIntranetRelease") }
    "release" { @("assembleRelease") }
    "all" { @("assembleDebug", "assembleUltraDebug", "assembleIntranetRelease", "assembleRelease") }
  }

  foreach ($task in $tasks) {
    $args = @("--no-daemon")
    if ($Offline) {
      $args += "--offline"
    }
    if ($ReleaseApiBaseUrl.Trim().Length -gt 0) {
      $args += "-PAPSYS_RELEASE_API_BASE_URL=$ReleaseApiBaseUrl"
    }
    if ($IntranetApiBaseUrl.Trim().Length -gt 0) {
      $args += "-PAPSYS_INTRANET_API_BASE_URL=$IntranetApiBaseUrl"
    }
    $args += ":app:$task"

    Write-Host "[APK] Build $task..."
    & .\gradlew.bat @args
    if ($LASTEXITCODE -ne 0) {
      throw "Gradle $task a echoue avec le code $LASTEXITCODE."
    }
  }

  Write-Host "[APK] Builds termines. Artefacts : app/build/outputs/apk/"
}
finally {
  Pop-Location
}
