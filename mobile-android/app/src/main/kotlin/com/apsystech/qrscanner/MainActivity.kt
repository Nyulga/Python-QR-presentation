package com.apsystech.qrscanner

import android.Manifest
import android.content.Intent
import android.content.SharedPreferences
import android.content.res.ColorStateList
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.Typeface
import android.media.AudioManager
import android.media.ToneGenerator
import android.net.Uri
import android.os.Bundle
import android.text.InputType
import android.view.Gravity
import android.view.ScaleGestureDetector
import android.view.View
import android.view.ViewGroup
import android.widget.ArrayAdapter
import android.widget.AdapterView
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.Spinner
import android.widget.TextView
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.activity.SystemBarStyle
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.camera.core.Camera
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.Preview
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.lifecycle.lifecycleScope
import com.google.android.material.button.MaterialButton
import com.google.android.material.textfield.TextInputEditText
import com.google.gson.Gson
import com.google.gson.JsonSyntaxException
import com.google.gson.reflect.TypeToken
import com.google.mlkit.vision.barcode.BarcodeScanning
import com.google.mlkit.vision.barcode.BarcodeScanner
import com.google.mlkit.vision.barcode.BarcodeScannerOptions
import com.google.mlkit.vision.barcode.common.Barcode
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.ResponseBody
import retrofit2.Response
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

class MainActivity : AppCompatActivity() {
  private lateinit var prefs: SharedPreferences
  private lateinit var scanner: BarcodeScanner
  private lateinit var cameraExecutor: ExecutorService

  private val finishedManufacturingStatus = "Produit fabriqué"
  private val qualityInProgressStatus = "Contrôle qualité en cours"
  private val shippedStatus = "Expédié"
  private val stockLocation = "Stock"
  private val clientLocation = "Client"

  private lateinit var loginPanel: View
  private lateinit var menuPanel: View
  private lateinit var scannerPanel: View
  private lateinit var webPanel: View
  private lateinit var webHeaderBar: View
  private lateinit var mobileTabBar: View
  private lateinit var loginSiteInput: EditText
  private lateinit var loginUsernameInput: EditText
  private lateinit var loginPasswordInput: EditText
  private lateinit var loginButton: Button
  private lateinit var loginStatus: TextView
  private lateinit var menuUserText: TextView
  private lateinit var webTitleText: TextView
  private lateinit var webMenuButton: Button
  private lateinit var webReloadButton: Button
  private lateinit var nativeContent: LinearLayout
  private lateinit var menuFromScannerButton: Button
  private lateinit var scannerTitleText: TextView
  private lateinit var countText: TextView
  private lateinit var previewView: PreviewView
  private lateinit var goodScanFlash: View
  private lateinit var scanStatus: TextView
  private lateinit var lastSerialText: TextView
  private lateinit var serialTable: LinearLayout
  private lateinit var productSpinner: Spinner
  private lateinit var updateLastButton: Button
  private lateinit var exportSiteButton: Button
  private lateinit var clearButton: Button

  private val gson = Gson()
  private val toneGenerator = ToneGenerator(AudioManager.STREAM_NOTIFICATION, 80)
  private val scans = mutableListOf<OfflineScan>()
  private var camera: Camera? = null
  private var cameraProvider: ProcessCameraProvider? = null
  private var lastScanValue = ""
  private var lastScanAt = 0L
  private var lastRawScanValue = ""
  private var lastRawScanAt = 0L
  private var currentIndex = -1
  private var activeSiteUrl = ""
  private var activeCsrfToken = ""
  private var activeUsername = ""
  private var activePassword = ""
  private var activeRole = ""
  private var activeStatuses = listOf<String>()
  private var activeClientOptions = listOf<String>()
  private val batchProducts = linkedMapOf<String, ProductDto>()
  private var batchRejectedSerials = setOf<String>()
  private val batchRejectedReasons = linkedMapOf<String, String>()
  private var batchNeedsAssignmentSerials = setOf<String>()
  private var batchStage = BatchStage.SCANNING
  private var scannerMode = ScannerMode.PRODUCTION_BATCH
  private var currentNativeScreen: (() -> Unit)? = null
  private var scannerZoomRatio = 0f

  private val fallbackProducts = listOf(
    "Numéro de série non affecté",
    "Tête T4",
    "Rallonge T4",
    "Embase T4",
    "Tête Muza",
    "Caisson Muza",
    "Muza Touch",
    "Sous-ensemble non cree"
  )

  private val fallbackStatuses = listOf(
    "Non affecté",
    qualityInProgressStatus,
    finishedManufacturingStatus,
    shippedStatus,
    "Non conforme"
  )

  private val cameraPermissionLauncher = registerForActivityResult(
    ActivityResultContracts.RequestPermission()
  ) { granted ->
    if (granted) {
      startCamera()
    } else {
      scanStatus.text = "Permission camera refusee"
    }
  }

  override fun onCreate(savedInstanceState: Bundle?) {
    super.onCreate(savedInstanceState)
    enableEdgeToEdge(
      statusBarStyle = SystemBarStyle.dark(Color.TRANSPARENT),
      navigationBarStyle = SystemBarStyle.dark(ContextCompat.getColor(this, R.color.apsys_blue_dark))
    )
    WindowCompat.setDecorFitsSystemWindows(window, false)
    setContentView(R.layout.activity_main)
    applySystemBarInsets()

    prefs = getSharedPreferences("apsys_qr_offline", MODE_PRIVATE)
    scannerZoomRatio = prefs.getFloat("scanner_zoom_ratio", 0f)
    cameraExecutor = Executors.newSingleThreadExecutor()
    scanner = BarcodeScanning.getClient(
      BarcodeScannerOptions.Builder()
        .setBarcodeFormats(Barcode.FORMAT_QR_CODE)
        .build()
    )

    bindViews()
    setupLists()
    setupActions()
    setupBackHandling()
    loadScans()
    renderScans()
    if (BuildConfig.OFFLINE_DEMO) {
      startOfflineDemoSession()
    } else {
      showLoginScreen()
    }
  }

  override fun onDestroy() {
    super.onDestroy()
    cameraProvider?.unbindAll()
    scanner.close()
    toneGenerator.release()
    cameraExecutor.shutdown()
  }

  private fun bindViews() {
    loginPanel = findViewById(R.id.loginPanel)
    menuPanel = findViewById(R.id.menuPanel)
    scannerPanel = findViewById(R.id.scannerPanel)
    webPanel = findViewById(R.id.webPanel)
    webHeaderBar = findViewById(R.id.webHeaderBar)
    mobileTabBar = findViewById(R.id.mobileTabBar)
    loginSiteInput = findViewById(R.id.loginSiteInput)
    loginUsernameInput = findViewById(R.id.loginUsernameInput)
    loginPasswordInput = findViewById(R.id.loginPasswordInput)
    loginButton = findViewById(R.id.loginButton)
    loginStatus = findViewById(R.id.loginStatus)
    menuUserText = findViewById(R.id.menuUserText)
    webTitleText = findViewById(R.id.webTitleText)
    webMenuButton = findViewById(R.id.webMenuButton)
    webReloadButton = findViewById(R.id.webReloadButton)
    nativeContent = findViewById(R.id.nativeContent)
    menuFromScannerButton = findViewById(R.id.menuFromScannerButton)
    scannerTitleText = findViewById(R.id.scannerTitleText)
    countText = findViewById(R.id.countText)
    previewView = findViewById(R.id.previewView)
    goodScanFlash = findViewById(R.id.goodScanFlash)
    scanStatus = findViewById(R.id.scanStatus)
    lastSerialText = findViewById(R.id.lastSerialText)
    serialTable = findViewById(R.id.serialTable)
    productSpinner = findViewById(R.id.productSpinner)
    updateLastButton = findViewById(R.id.updateLastButton)
    exportSiteButton = findViewById(R.id.exportSiteButton)
    clearButton = findViewById(R.id.clearButton)
  }

  private fun applySystemBarInsets() {
    val root = findViewById<View>(R.id.rootLayout)
    val header = findViewById<View>(R.id.headerBar)
    val content = findViewById<View>(R.id.contentScroll)
    val nativeScroll = findViewById<View>(R.id.nativeScroll)
    val mobileTab = findViewById<View>(R.id.mobileTabBar)
    val webHeader = findViewById<View>(R.id.webHeaderBar)
    val login = findViewById<View>(R.id.loginPanel)
    val menu = findViewById<View>(R.id.menuPanel)

    val headerPaddingLeft = header.paddingLeft
    val headerPaddingTop = header.paddingTop
    val headerPaddingRight = header.paddingRight
    val headerPaddingBottom = header.paddingBottom
    val webHeaderPaddingLeft = webHeader.paddingLeft
    val webHeaderPaddingTop = webHeader.paddingTop
    val webHeaderPaddingRight = webHeader.paddingRight
    val webHeaderPaddingBottom = webHeader.paddingBottom
    val loginPaddingLeft = login.paddingLeft
    val loginPaddingTop = login.paddingTop
    val loginPaddingRight = login.paddingRight
    val loginPaddingBottom = login.paddingBottom
    val menuPaddingLeft = menu.paddingLeft
    val menuPaddingTop = menu.paddingTop
    val menuPaddingRight = menu.paddingRight
    val menuPaddingBottom = menu.paddingBottom
    val contentPaddingLeft = content.paddingLeft
    val contentPaddingTop = content.paddingTop
    val contentPaddingRight = content.paddingRight
    val contentPaddingBottom = content.paddingBottom
    val nativeScrollPaddingLeft = nativeScroll.paddingLeft
    val nativeScrollPaddingTop = nativeScroll.paddingTop
    val nativeScrollPaddingRight = nativeScroll.paddingRight
    val nativeScrollPaddingBottom = nativeScroll.paddingBottom
    val mobileTabPaddingLeft = mobileTab.paddingLeft
    val mobileTabPaddingTop = mobileTab.paddingTop
    val mobileTabPaddingRight = mobileTab.paddingRight
    val mobileTabPaddingBottom = mobileTab.paddingBottom

    ViewCompat.setOnApplyWindowInsetsListener(root) { _, insets ->
      val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars())
      header.setPadding(
        headerPaddingLeft + bars.left,
        headerPaddingTop + bars.top,
        headerPaddingRight + bars.right,
        headerPaddingBottom
      )
      webHeader.setPadding(
        webHeaderPaddingLeft + bars.left,
        webHeaderPaddingTop + bars.top,
        webHeaderPaddingRight + bars.right,
        webHeaderPaddingBottom
      )
      login.setPadding(
        loginPaddingLeft + bars.left,
        loginPaddingTop + bars.top,
        loginPaddingRight + bars.right,
        loginPaddingBottom + bars.bottom
      )
      menu.setPadding(
        menuPaddingLeft + bars.left,
        menuPaddingTop + bars.top,
        menuPaddingRight + bars.right,
        menuPaddingBottom + bars.bottom
      )
      content.setPadding(
        contentPaddingLeft + bars.left,
        contentPaddingTop,
        contentPaddingRight + bars.right,
        contentPaddingBottom + bars.bottom
      )
      nativeScroll.setPadding(
        nativeScrollPaddingLeft + bars.left,
        nativeScrollPaddingTop + bars.top,
        nativeScrollPaddingRight + bars.right,
        nativeScrollPaddingBottom
      )
      mobileTab.setPadding(
        mobileTabPaddingLeft + bars.left,
        mobileTabPaddingTop,
        mobileTabPaddingRight + bars.right,
        mobileTabPaddingBottom + bars.bottom
      )
      insets
    }
    ViewCompat.requestApplyInsets(root)
  }

  private fun setupLists() {
    setSpinnerItems(productSpinner, fallbackProducts)
    activeStatuses = fallbackStatuses
  }

  private fun setupActions() {
    if (BuildConfig.OFFLINE_DEMO) {
      loginSiteInput.visibility = View.GONE
      loginUsernameInput.visibility = View.GONE
      loginPasswordInput.visibility = View.GONE
      loginButton.text = "Ouvrir le mode ultra debug"
      loginButton.setOnClickListener { startOfflineDemoSession() }
    } else {
      if (BuildConfig.DEBUG) {
        loginSiteInput.visibility = View.VISIBLE
        loginSiteInput.setText(prefs.getString("site_url", BuildConfig.API_BASE_URL))
      } else {
        loginSiteInput.visibility = View.GONE
        loginSiteInput.setText(BuildConfig.API_BASE_URL)
        prefs.edit().remove("site_url").apply()
      }
      loginUsernameInput.setText(prefs.getString("site_username", ""))
      loginButton.setOnClickListener {
        loginToSite(
          configuredSiteUrl(),
          loginUsernameInput.text?.toString().orEmpty(),
          loginPasswordInput.text?.toString().orEmpty()
        )
      }
    }
    menuFromScannerButton.setOnClickListener { showMenuScreen() }
    webMenuButton.setOnClickListener { showMenuScreen() }
    webReloadButton.setOnClickListener { currentNativeScreen?.invoke() }
    listOf(R.id.tabHomeButton, R.id.tabProductsButton, R.id.tabScanButton, R.id.tabQualityButton, R.id.tabPlusButton)
      .map { findViewById<Button>(it) }
      .forEach { button ->
        button.isAllCaps = false
        button.letterSpacing = 0f
      }
    findViewById<Button>(R.id.tabHomeButton).setOnClickListener { showAtelierHomeScreen() }
    findViewById<Button>(R.id.tabProductsButton).setOnClickListener { openProductsScreen() }
    findViewById<Button>(R.id.tabScanButton).setOnClickListener { showScannerModePicker() }
    findViewById<Button>(R.id.tabQualityButton).setOnClickListener { openQualityScreen() }
    findViewById<Button>(R.id.tabPlusButton).setOnClickListener { openPlusScreen() }
    findViewById<Button>(R.id.menuScanButton).setOnClickListener {
      showScannerScreen(ScannerMode.PRODUCTION_BATCH)
    }
    findViewById<Button>(R.id.menuLogisticsScanButton).setOnClickListener {
      showScannerScreen(ScannerMode.LOGISTICS)
    }
    findViewById<Button>(R.id.menuDashboardButton).setOnClickListener {
      showDashboardScreen()
    }
    findViewById<Button>(R.id.menuQualityButton).setOnClickListener {
      showQualityScreen()
    }
    findViewById<Button>(R.id.menuManufacturingButton).setOnClickListener {
      showManufacturingScreen()
    }
    findViewById<Button>(R.id.menuProductsButton).setOnClickListener {
      showProductsScreen()
    }
    findViewById<Button>(R.id.menuGenerateButton).setOnClickListener {
      showSerialGenerateScreen()
    }
    findViewById<Button>(R.id.menuTrashButton).setOnClickListener {
      showSerialManageScreen()
    }
    findViewById<Button>(R.id.menuUsersButton).setOnClickListener {
      showUsersScreen()
    }
    findViewById<Button>(R.id.menuPasswordButton).setOnClickListener {
      showPasswordScreen()
    }
    findViewById<Button>(R.id.logoutButton).setOnClickListener { logoutToLogin() }
    updateLastButton.setOnClickListener { handleBatchPrimaryAction() }
    exportSiteButton.setOnClickListener { handleBatchSecondaryAction() }
    clearButton.setOnClickListener { confirmClear() }

    val scaleDetector = ScaleGestureDetector(
      this,
      object : ScaleGestureDetector.SimpleOnScaleGestureListener() {
        override fun onScale(detector: ScaleGestureDetector): Boolean {
          val zoomState = camera?.cameraInfo?.zoomState?.value ?: return false
          val nextZoom = (zoomState.zoomRatio * detector.scaleFactor)
            .coerceIn(zoomState.minZoomRatio, zoomState.maxZoomRatio)
          camera?.cameraControl?.setZoomRatio(nextZoom)
          scannerZoomRatio = nextZoom
          return true
        }

        override fun onScaleEnd(detector: ScaleGestureDetector) {
          prefs.edit().putFloat("scanner_zoom_ratio", scannerZoomRatio).apply()
        }
      }
    )

    previewView.setOnTouchListener { _, event ->
      scaleDetector.onTouchEvent(event)
      true
    }
  }

  private fun configuredSiteUrl(): String {
    return if (BuildConfig.DEBUG) {
      loginSiteInput.text?.toString().orEmpty()
    } else {
      BuildConfig.API_BASE_URL
    }
  }

  private fun setupBackHandling() {
    onBackPressedDispatcher.addCallback(
      this,
      object : OnBackPressedCallback(true) {
        override fun handleOnBackPressed() {
          when {
            webPanel.visibility == View.VISIBLE -> {
              if (webTitleText.text?.toString() == "Atelier") finish() else showMenuScreen()
            }
            scannerPanel.visibility == View.VISIBLE -> showMenuScreen()
            menuPanel.visibility == View.VISIBLE -> finish()
            else -> finish()
          }
        }
      }
    )
  }

  private fun showLoginScreen(message: String = "") {
    stopCamera()
    loginPanel.visibility = View.VISIBLE
    menuPanel.visibility = View.GONE
    scannerPanel.visibility = View.GONE
    webPanel.visibility = View.GONE
    webHeaderBar.visibility = View.GONE
    mobileTabBar.visibility = View.GONE
    loginPasswordInput.text?.clear()
    loginStatus.text = message
  }

  private fun showMenuScreen() {
    if (BuildConfig.OFFLINE_DEMO || activeUsername.isNotBlank()) {
      showAtelierHomeScreen()
      return
    }

    stopCamera()
    loginPanel.visibility = View.GONE
    menuPanel.visibility = View.VISIBLE
    scannerPanel.visibility = View.GONE
    webPanel.visibility = View.GONE
    webHeaderBar.visibility = View.GONE
    mobileTabBar.visibility = View.GONE
    menuUserText.text = "Menu Innled QR"
    configureMenuForRole()
  }

  private fun configureMenuForRole() {
    val isAdmin = activeRole == "superadmin" || activeRole == "admin"
    val isSuperAdmin = activeRole == "superadmin"
    findViewById<Button>(R.id.menuGenerateButton).visibility = if (isAdmin) View.VISIBLE else View.GONE
    findViewById<Button>(R.id.menuTrashButton).visibility = if (isAdmin) View.VISIBLE else View.GONE
    findViewById<Button>(R.id.menuUsersButton).visibility = if (isSuperAdmin) View.VISIBLE else View.GONE
  }


  private fun startOfflineDemoSession() {
    // Mode ultra debug : session locale volontairement sans NAS ni API distante.
    ApiClient.clearCookies()
    activeSiteUrl = ""
    activeCsrfToken = "demo-csrf"
    activeUsername = "demo"
    activePassword = ""
    activeRole = "superadmin"
    activeStatuses = fallbackStatuses
    activeClientOptions = listOf("Hotel Neptune", "Atelier demo", "Client test")
    setSpinnerItems(productSpinner, fallbackProducts)
    showAtelierHomeScreen()
  }

  private fun showAtelierHomeScreen() {
    if (BuildConfig.OFFLINE_DEMO) {
      showDemoNativeScreen("Atelier", { showAtelierHomeScreen() }) {
        renderAtelierHome(demoDashboardResponse(), demo = true)
      }
      return
    }

    if (activeSiteUrl.isBlank()) {
      showLoginScreen("Connecte-toi pour ouvrir l'atelier mobile")
      return
    }

    loadNativeScreen(
      "Atelier",
      { showAtelierHomeScreen() },
      MobileDashboardResponse::class.java,
      { it.dashboard("") }
    ) { response ->
      updateCsrf(response.csrfToken)
      activeClientOptions = cleanOptions(response.systemFieldOptions?.get("client"))
      renderAtelierHome(response, demo = false)
    }
  }

  private fun renderAtelierHome(response: MobileDashboardResponse, demo: Boolean) {
    useNativeHomeLayout()
    nativeContent.removeAllViews()

    addHomeHeader()

    val body = LinearLayout(this).apply {
      orientation = LinearLayout.VERTICAL
      minimumHeight = resources.displayMetrics.heightPixels - dp(190)
      setBackgroundColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_background))
      setPadding(dp(12), dp(18), dp(12), dp(116))
    }
    nativeContent.addView(
      body,
      LinearLayout.LayoutParams(
        ViewGroup.LayoutParams.MATCH_PARENT,
        ViewGroup.LayoutParams.WRAP_CONTENT
      )
    )

    addHomeScanCard(body)
    addHomeSectionLabel("VUE RAPIDE", body)
    addHomeStatGrid(
      body,
      listOf(
        HomeStatItem("Non affectés", stat(response.stats, "non_affecte"), R.color.apsys_orange),
        HomeStatItem("En stock", stat(response.stats, "stock"), R.color.apsys_green),
        HomeStatItem("Contrôles OK", stat(response.qualityStats, "ok"), R.color.apsys_green),
        HomeStatItem("QC à traiter", stat(response.qualityStats, "a_traiter"), android.R.color.holo_red_dark)
      )
    )
  }
  private fun showDemoNativeScreen(title: String, reload: () -> Unit, render: () -> Unit) {
    currentNativeScreen = reload
    stopCamera()
    loginPanel.visibility = View.GONE
    menuPanel.visibility = View.GONE
    scannerPanel.visibility = View.GONE
    webPanel.visibility = View.VISIBLE
    webHeaderBar.visibility = View.GONE
    mobileTabBar.visibility = View.VISIBLE
    webTitleText.text = title
    useNativeDefaultLayout()
    nativeContent.removeAllViews()
    render()
  }

  private fun demoDashboardResponse(): MobileDashboardResponse {
    return MobileDashboardResponse(
      csrfToken = "demo-csrf",
      isAdmin = true,
      isSuperadmin = true,
      categories = fallbackProducts,
      statuses = fallbackStatuses,
      stats = mapOf(
        "actifs" to 192,
        "non_affecte" to 185,
        "stock" to 3,
        "sav" to 2,
        "corbeille" to 4
      ),
      qualityStats = mapOf("ok" to 4, "a_traiter" to 0),
      qualityAlerts = demoProducts().filter { it.statut == qualityInProgressStatus },
      systemFieldOptions = mapOf("client" to activeClientOptions)
    )
  }

  private fun demoProducts(): List<ProductDto> {
    return listOf(
      ProductDto(serial = "T4-0004821", productFamily = "Tete T4", produit = "Tete T4", statut = finishedManufacturingStatus, emplacement = stockLocation, dateFab = todayForProduct(), ordreFabrication = "OF-2406"),
      ProductDto(serial = "T4-0004822", productFamily = "Tete T4", produit = "Tete T4", statut = finishedManufacturingStatus, emplacement = stockLocation, dateFab = todayForProduct(), ordreFabrication = "OF-2406"),
      ProductDto(serial = "MUZA-000318", productFamily = "Muza", produit = "Muza Touch", statut = qualityInProgressStatus, emplacement = qualityInProgressStatus, dateFab = todayForProduct(), ordreFabrication = "OF-2410"),
      ProductDto(serial = "T4-0004760", productFamily = "Rallonge T4", produit = "Rallonge T4", statut = shippedStatus, emplacement = clientLocation, client = "Hotel Neptune", dateFab = "2026-06-20", ordreFabrication = "OF-2380"),
      ProductDto(serial = "T4-0004698", productFamily = "Embase T4", produit = "Embase T4", statut = "KO", emplacement = "SAV", dateFab = "2026-06-18", ordreFabrication = "OF-2375")
    )
  }

  private fun demoProduct(serial: String): ProductDto? {
    return demoProducts().firstOrNull { it.serial == serial }
  }

  private fun openProductsScreen() {
    if (BuildConfig.OFFLINE_DEMO) showDemoProductsScreen() else showProductsScreen()
  }

  private fun openManufacturingScreen() {
    if (BuildConfig.OFFLINE_DEMO) showDemoManufacturingScreen() else showManufacturingScreen()
  }

  private fun openQualityScreen() {
    if (BuildConfig.OFFLINE_DEMO) showDemoQualityScreen() else showQualityScreen()
  }

  private fun openPlusScreen() {
    if (BuildConfig.OFFLINE_DEMO) showDemoPlusScreen() else showSerialGenerateScreen()
  }

  private fun showDemoProductsScreen() {
    showDemoNativeScreen("Produits", { showDemoProductsScreen() }) {
      addSection("Liste produits demo")
      demoProducts().forEach { product ->
        val card = addCard()
        addText(product.serial.orEmpty(), card, 16f, true)
        addText("${product.produit.orEmpty()} - ${product.statut.orEmpty()}", card, 13f)
        addText("Emplacement : ${product.emplacement.orEmpty().ifBlank { "non renseigne" }}", card, 12f)
        addButton("Ouvrir la fiche", card, primary = true) { showDemoProductDetail(product.serial.orEmpty()) }
      }
    }
  }

  private fun showDemoProductDetail(serial: String) {
    val product = demoProduct(serial) ?: ProductDto(serial = serial, produit = "Produit demo", statut = finishedManufacturingStatus, emplacement = stockLocation)
    showDemoNativeScreen("Fiche produit", { showDemoProductDetail(serial) }) {
      val card = addCard()
      addText(product.serial.orEmpty(), card, 22f, true)
      addText(product.produit.orEmpty().ifBlank { "Produit non renseigne" }, card, 15f, true)
      addText("Statut : ${product.statut.orEmpty()} | Emplacement : ${product.emplacement.orEmpty()}", card, 13f)
      addText("Client : ${product.client.orEmpty().ifBlank { "non renseigne" }}", card, 13f)
      addButton("Mouvement de stock", primary = true) { addText("Mouvement simule en ultra debug.", textSize = 14f, bold = true) }
      addButton("Controle qualite") { showDemoQualityScreen(serial) }
      addButton("Actions logistique") { showDemoLogisticsScreen(listOf(product.serial.orEmpty())) }
    }
  }

  private fun showDemoManufacturingScreen() {
    showDemoNativeScreen("Fin fabrication", { showDemoManufacturingScreen() }) {
      addStatStrip(listOf("Fiches a remplir" to 2, "Prets stock" to 2))
      addSection("Lot atelier demo")
      listOf("T4-0004821", "T4-0004822").forEach { serial ->
        val card = addCard()
        addText(serial, card, 16f, true)
        addText("Date fabrication : ${todayForProduct()} | OF : OF-2406", card, 13f)
        addButton("Mettre en stock", card, primary = true) { addText("$serial passe en stock dans la simulation.", textSize = 14f, bold = true) }
      }
    }
  }

  private fun showDemoQualityScreen(serial: String = "") {
    showDemoNativeScreen("Controle qualite", { showDemoQualityScreen(serial) }) {
      val products = if (serial.isBlank()) demoProducts().filter { it.statut == qualityInProgressStatus } else listOfNotNull(demoProduct(serial))
      if (products.isEmpty()) {
        addText("Aucun controle qualite demo en attente.", textSize = 15f, bold = true)
      }
      products.forEach { product ->
        val card = addCard()
        addText(product.serial.orEmpty(), card, 18f, true)
        addText("${product.produit.orEmpty()} - etape 2 / 5", card, 13f)
        addText("Aspect visuel : OK", card, 13f)
        addText("Intensite LED : 4980", card, 13f)
        addText("Test tactile : a controler", card, 13f, true)
        addButton("Valider etape demo", card, primary = true) { addText("Etape QC simulee : serveur non appele.", textSize = 14f, bold = true) }
      }
    }
  }

  private fun showDemoLogisticsScreen(serials: List<String> = listOf("T4-0004821", "T4-0004822")) {
    showDemoNativeScreen("Logistique", { showDemoLogisticsScreen(serials) }) {
      val accepted = serials.mapNotNull { demoProduct(it) }.filter { it.statut == finishedManufacturingStatus && it.emplacement == stockLocation }
      addText("${accepted.size} produit(s) stock acceptes pour expedition.", textSize = 16f, bold = true)
      accepted.forEach { product ->
        val card = addCard()
        addText(product.serial.orEmpty(), card, 15f, true)
        addText(product.produit.orEmpty(), card, 13f)
      }
      val clientInput = addInput("Client", "Hotel Neptune")
      val orderInput = addInput("Commande", "CMD-8742")
      addInput("Bon de livraison", "BL-2026-0627")
      addInput("Transporteur", "Colissimo")
      addButton("Creer bundle + expedier", primary = true) {
        addText("Bundle demo cree pour ${clientInput.text} / ${orderInput.text}. Aucun serveur appele.", textSize = 14f, bold = true)
      }
      addButton("Expedier sans bundle") {
        addText("Expedition demo simulee sans bundle.", textSize = 14f, bold = true)
      }
    }
  }

  private fun showDemoPlusScreen() {
    showDemoNativeScreen("Plus", { showDemoPlusScreen() }) {
      addSection("Fonctions conservees")
      addButton("Generer numeros demo", primary = true) { addText("25 numeros demo generes localement.", textSize = 14f, bold = true) }
      addButton("Exports demo") { addText("Export demo pret, sans ecriture serveur.", textSize = 14f, bold = true) }
      addButton("Utilisateurs demo") { addText("operateur / admin / superadmin visibles en simulation.", textSize = 14f, bold = true) }
      addButton("Mot de passe demo") { addText("Changement de mot de passe non envoye en ultra debug.", textSize = 14f, bold = true) }
      addButton("Retour accueil") { showAtelierHomeScreen() }
    }
  }
  private fun showScannerScreen() {
    showScannerScreen(scannerMode)
  }

  private fun showScannerScreen(mode: ScannerMode) {
    if (scannerMode != mode) {
      scannerMode = mode
      scans.clear()
      currentIndex = -1
      resetBatchProgress()
      saveScans()
    } else {
      scannerMode = mode
    }
    loginPanel.visibility = View.GONE
    menuPanel.visibility = View.GONE
    scannerPanel.visibility = View.VISIBLE
    webPanel.visibility = View.GONE
    webHeaderBar.visibility = View.GONE
    mobileTabBar.visibility = View.GONE
    scannerTitleText.text = when (scannerMode) {
      ScannerMode.PRODUCTION_BATCH -> "Scanner lot"
      ScannerMode.LOGISTICS -> "Scan logistique"
    }
    scanStatus.text = when (scannerMode) {
      ScannerMode.PRODUCTION_BATCH -> "Mode production : scanne le lot atelier"
      ScannerMode.LOGISTICS -> "Mode logistique : Produit fabriqué + emplacement Stock"
    }
    if (BuildConfig.OFFLINE_DEMO && scans.isEmpty()) {
      seedDemoScansForMode()
    }
    renderScans()
    requestCameraIfNeeded()
  }

  private fun logoutToLogin() {
    ApiClient.clearCookies()
    activeSiteUrl = ""
    activeCsrfToken = ""
    activeUsername = ""
    activePassword = ""
    activeRole = ""
    activeClientOptions = emptyList()
    showLoginScreen("Deconnecte")
  }

  private fun stopCamera() {
    cameraProvider?.unbindAll()
    camera = null
  }

  private fun requestCameraIfNeeded() {
    if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
      startCamera()
    } else {
      cameraPermissionLauncher.launch(Manifest.permission.CAMERA)
    }
  }

  private fun startCamera() {
    val cameraProviderFuture = ProcessCameraProvider.getInstance(this)

    cameraProviderFuture.addListener({
      val provider = cameraProviderFuture.get()
      cameraProvider = provider
      val preview = Preview.Builder()
        .build()
        .also { it.setSurfaceProvider(previewView.surfaceProvider) }
      val analysis = ImageAnalysis.Builder()
        .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
        .build()
        .also {
          it.setAnalyzer(cameraExecutor, QrAnalyzer(scanner) { rawValue ->
            runOnUiThread { handleQr(rawValue) }
          })
        }

      provider.unbindAll()
      camera = provider.bindToLifecycle(
        this,
        CameraSelector.DEFAULT_BACK_CAMERA,
        preview,
        analysis
      )
      val zoomState = camera?.cameraInfo?.zoomState?.value
      if (zoomState != null && scannerZoomRatio > 0f) {
        val restoredZoom = scannerZoomRatio.coerceIn(zoomState.minZoomRatio, zoomState.maxZoomRatio)
        scannerZoomRatio = restoredZoom
        camera?.cameraControl?.setZoomRatio(restoredZoom)
      } else {
        camera?.cameraControl?.setLinearZoom(0.05f)
      }
      scanStatus.text = when (scannerMode) {
        ScannerMode.PRODUCTION_BATCH -> "Scanner QR integre - zoom par pincement"
        ScannerMode.LOGISTICS -> "Scan logistique - vérifie Produit fabriqué + Stock"
      }
    }, ContextCompat.getMainExecutor(this))
  }

  private fun handleQr(rawValue: String) {
    val rawScan = rawValue.trim()
    val now = System.currentTimeMillis()

    if (rawScan.isBlank()) {
      return
    }

    if (rawScan == lastRawScanValue && now - lastRawScanAt < 1600L) {
      return
    }

    lastRawScanValue = rawScan
    lastRawScanAt = now
    scanStatus.text = "Lecture QR..."

    lifecycleScope.launch {
      val result = runCatching {
        withContext(Dispatchers.IO) {
          extractSerial(rawScan)
        }
      }

      result
        .onSuccess { resolution ->
          updateCsrf(resolution.csrfToken)
          val serial = resolution.serial
          if (serial.isBlank()) {
            return@onSuccess
          }

          val resolvedAt = System.currentTimeMillis()
          if (serial == lastScanValue && resolvedAt - lastScanAt < 1600L) {
            return@onSuccess
          }

          lastScanValue = serial
          lastScanAt = resolvedAt
          addOfflineScan(serial)
        }
        .onFailure { error ->
          val message = qrScanErrorMessage(error)
          scanStatus.text = message
          Toast.makeText(this@MainActivity, message, Toast.LENGTH_SHORT).show()
        }
    }
  }

  private fun addOfflineScan(serial: String) {
    val existingIndex = scans.indexOfFirst { it.serial == serial }

    if (existingIndex >= 0) {
      currentIndex = existingIndex
      scanStatus.text = "Doublon ignore : $serial"
      renderScans()
      return
    }

    if (batchStage != BatchStage.SCANNING) {
      if (scannerMode == ScannerMode.LOGISTICS) {
        scanStatus.text = "Lot deja verifie : utilise Creer / expedier ou vide la liste."
        renderScans()
        return
      }
      resetBatchProgress()
    }

    val scan = OfflineScan(
      serial = serial,
      produit = "",
      statut = "",
      client = "",
      dateFab = todayForProduct(),
      commentaire = "",
      scannedAt = timestampForCsv()
    )

    scans.add(scan)
    currentIndex = scans.lastIndex
    saveScans()
    renderScans()
    playGoodScanFeedback()
    scanStatus.text = if (scannerMode == ScannerMode.LOGISTICS) {
      "Ajoute : $serial - appuie sur Verifier stock"
    } else {
      "Ajoute : $serial"
    }
  }

  private fun resetBatchProgress() {
    batchStage = BatchStage.SCANNING
    batchProducts.clear()
    batchRejectedSerials = emptySet()
    batchRejectedReasons.clear()
    batchNeedsAssignmentSerials = emptySet()
  }


  private fun seedDemoScansForMode() {
    // Donnees de test chargees uniquement en ultra debug pour pouvoir tester sans QR ni NAS.
    val serials = when (scannerMode) {
      ScannerMode.PRODUCTION_BATCH -> listOf("T4-0004821", "SN-A-AFFECTER")
      ScannerMode.LOGISTICS -> listOf("T4-0004821", "MUZA-000318")
    }
    scans.clear()
    serials.forEach { serial ->
      scans.add(
        OfflineScan(
          serial = serial,
          produit = demoProduct(serial)?.produit.orEmpty(),
          statut = demoProduct(serial)?.statut.orEmpty(),
          client = demoProduct(serial)?.client.orEmpty(),
          dateFab = todayForProduct(),
          commentaire = "Demo ultra debug",
          scannedAt = timestampForCsv()
        )
      )
    }
    currentIndex = scans.lastIndex
    saveScans()
  }

  private fun handleDemoBatchPrimaryAction() {
    if (scans.isEmpty()) {
      scanStatus.text = "Aucun scan dans le lot demo"
      return
    }

    if (scannerMode == ScannerMode.LOGISTICS) {
      if (batchStage == BatchStage.SCANNING) {
        batchProducts.clear()
        batchRejectedReasons.clear()
        scans.forEach { scan ->
          val product = demoProduct(scan.serial)
          if (product?.statut == finishedManufacturingStatus && product.emplacement == stockLocation) {
            batchProducts[scan.serial] = product
          } else {
            batchRejectedReasons[scan.serial] = "Refuse : ${product?.emplacement ?: "introuvable"}"
          }
        }
        batchRejectedSerials = batchRejectedReasons.keys
        batchStage = BatchStage.VERIFIED
        renderScans()
        scanStatus.text = "${verifiedBatchSerials().size} en stock / ${batchRejectedSerials.size} refuse(s)"
      } else {
        showDemoLogisticsScreen(verifiedBatchSerials())
      }
      return
    }

    when (batchStage) {
      BatchStage.SCANNING -> {
        batchProducts.clear()
        batchNeedsAssignmentSerials = emptySet()
        scans.forEach { scan ->
          val product = demoProduct(scan.serial)
          if (product == null) {
            batchProducts[scan.serial] = ProductDto(serial = scan.serial, produit = "Sous-ensemble non affecte", statut = "Non affecte")
            batchNeedsAssignmentSerials = batchNeedsAssignmentSerials + scan.serial
          } else {
            batchProducts[scan.serial] = product
          }
        }
        batchRejectedSerials = emptySet()
        batchStage = BatchStage.VERIFIED
        renderScans()
        scanStatus.text = "Lot production demo verifie : ${batchNeedsAssignmentSerials.size} a affecter"
      }
      BatchStage.VERIFIED -> {
        batchStage = BatchStage.ASSIGNED
        renderScans()
        showDemoManufacturingScreen()
      }
      BatchStage.ASSIGNED -> showDemoQualityScreen()
    }
  }
  private fun handleScanWorkflow(serial: String) {
    scanStatus.text = "Analyse du numero : $serial"
    lifecycleScope.launch {
      val result = runCatching {
        withContext(Dispatchers.IO) {
          readJson(api().checkScan(serial), ScanCheckResponse::class.java)
        }
      }
      result
        .onSuccess { response ->
          when {
            response.needsProductType || response.status == "unassigned" -> {
              addOfflineScan(serial)
              scanStatus.text = "Numero non affecte : choisis le Produit et le sous-ensemble puis applique a la liste."
            }
            response.nonConforming || response.nextAction == "non_conforming" -> {
              scanStatus.text = "$serial est non conforme. Consulte la fiche pour le detail."
              showDashboardScreen(serial)
            }
            response.needsManufacturingSheet || response.nextAction == "manufacturing_sheet" -> {
              scanStatus.text = "$serial : fiche fin de fabrication a remplir avant stock."
              showManufacturingScreen(listOf(serial))
            }
            response.readyForStock || response.nextAction == "move_to_stock" -> {
              confirmMoveToStock(response.product)
            }
            response.needsQualityControl || response.nextAction == "quality_control" -> {
              showQualityScreen(serial)
            }
            else -> {
              showDashboardScreen(serial)
            }
          }
        }
        .onFailure {
          scanStatus.text = it.localizedMessage ?: "Analyse impossible"
        }
    }
  }

  private fun confirmMoveToStock(product: ProductDto?) {
    if (product == null) {
      scanStatus.text = "Produit introuvable pour passage en stock"
      return
    }
    val serial = product.serial.orEmpty()
    if (serial.isBlank()) {
      scanStatus.text = "Produit introuvable pour passage en stock"
      return
    }
    AlertDialog.Builder(this)
      .setTitle("Controle OK")
      .setMessage("Passer $serial en stock ?")
      .setNegativeButton("Non") { _, _ -> showDashboardScreen(serial) }
      .setPositiveButton("Oui") { _, _ -> moveProductToStock(product) }
      .show()
  }

  private fun moveProductToStock(product: ProductDto) {
    val serial = product.serial.orEmpty()
    lifecycleScope.launch {
      val result = runCatching {
        withContext(Dispatchers.IO) {
          readJson(
            api().saveProduct(
              SaveProductRequest(
                csrfToken = activeCsrfToken,
                serial = serial,
                produit = product.produit.orEmpty(),
                produitSelect = product.produit.orEmpty(),
                sousEnsembleId = product.sousEnsembleId,
                productFamilyId = product.productFamilyId,
                statut = product.statut.orEmpty(),
                emplacement = "Stock",
                client = product.client.orEmpty(),
                dateFab = product.dateFab.orEmpty(),
                ordreFabrication = product.ordreFabrication.orEmpty(),
                commentaire = product.commentaire.orEmpty()
              )
            ),
            MobileDashboardResponse::class.java
          )
        }
      }
      result
        .onSuccess {
          updateCsrf(it.csrfToken)
          showDashboardScreen(serial)
        }
        .onFailure {
          scanStatus.text = it.localizedMessage ?: "Passage en stock impossible"
        }
    }
  }

  private suspend fun extractSerial(rawValue: String): ScanSerialResolution {
    val trimmed = rawValue.trim()
    if (trimmed.isBlank()) {
      return ScanSerialResolution("")
    }

    return try {
      val uri = Uri.parse(trimmed)
      val serial = uri.getQueryParameter("sn")
      if (!serial.isNullOrBlank()) {
        return ScanSerialResolution(normalizeSerial(serial))
      }

      val token = opaqueProductToken(uri)
      if (!token.isNullOrBlank()) {
        return resolveTokenToSerial(token)
      }

      ScanSerialResolution(normalizeSerial(trimmed))
    } catch (error: Exception) {
      if (trimmed.contains("/p/")) {
        throw IllegalStateException("QR inconnu ou illisible", error)
      }
      ScanSerialResolution(normalizeSerial(trimmed))
    }
  }

  private fun opaqueProductToken(uri: Uri): String? {
    val segments = uri.pathSegments
    val markerIndex = segments.indexOf("p")
    if (markerIndex < 0 || markerIndex >= segments.lastIndex) {
      return null
    }
    return segments.lastOrNull()?.trim()?.takeIf { it.isNotBlank() }
  }

  private fun normalizeSerial(value: String): String {
    return value.trim().uppercase(Locale.ROOT)
  }

  private fun qrScanErrorMessage(error: Throwable): String {
    val message = error.localizedMessage.orEmpty()
    return when {
      message.contains("ultra debug", ignoreCase = true) -> "Mode demo : QR token non resolu sans serveur"
      message.contains("Jeton", ignoreCase = true) -> "QR inconnu ou illisible"
      message.contains("HTTP 400", ignoreCase = true) -> "QR inconnu ou illisible"
      message.contains("HTTP 404", ignoreCase = true) -> "QR inconnu ou illisible"
      else -> message.ifBlank { "Lecture QR impossible" }
    }
  }

  private suspend fun resolveTokenToSerial(token: String): ScanSerialResolution {
    val response = readJson(api().resolveToken(token), ResolveTokenResponse::class.java)
    val serial = response.serial.orEmpty()
    if (serial.isBlank()) {
      throw IllegalStateException("QR inconnu ou illisible")
    }
    return ScanSerialResolution(normalizeSerial(serial), response.csrfToken)
  }

  private fun handleBatchPrimaryAction() {
    if (BuildConfig.OFFLINE_DEMO) {
      handleDemoBatchPrimaryAction()
      return
    }
    if (scannerMode == ScannerMode.LOGISTICS) {
      when (batchStage) {
        BatchStage.SCANNING -> verifyLogisticsBatch()
        BatchStage.VERIFIED,
        BatchStage.ASSIGNED -> showLogisticsActions()
      }
      return
    }
    when (batchStage) {
      BatchStage.SCANNING -> verifyScannedBatch()
      BatchStage.VERIFIED -> continueVerifiedBatch()
      BatchStage.ASSIGNED -> startBatchQuality()
    }
  }

  private fun handleBatchSecondaryAction() {
    if (scannerMode == ScannerMode.LOGISTICS) {
      confirmQuitLot()
      return
    }
    if (batchStage == BatchStage.SCANNING) {
      return
    }
    val options = arrayOf("Creer un bundle", "Expedier (sortie de stock)", "Quitter le lot")
    AlertDialog.Builder(this)
      .setTitle("Action sur le lot")
      .setItems(options) { _, which ->
        when (which) {
          0 -> createBundleFromBatch()
          1 -> shipBatch()
          else -> confirmQuitLot()
        }
      }
      .show()
  }

  private fun confirmQuitLot() {
    AlertDialog.Builder(this)
      .setTitle("Quitter le lot ?")
      .setMessage("La liste reste conservee sur ce telephone.")
      .setNegativeButton("Rester", null)
      .setPositiveButton("Quitter") { _, _ -> showMenuScreen() }
      .show()
  }

  private fun showLogisticsActions() {
    val serials = verifiedBatchSerials()
    if (serials.isEmpty()) {
      scanStatus.text = "Aucun produit en stock dans le lot"
      return
    }
    showNativeLoading("Actions logistique") { showLogisticsActions() }
    lifecycleScope.launch {
      val result = runCatching {
        withContext(Dispatchers.IO) {
          readJson(
            api().logisticsContext(serials.joinToString(",")),
            MobileLogisticsContextResponse::class.java
          )
        }
      }

      nativeContent.removeAllViews()
      result
        .onSuccess { response ->
          updateCsrf(response.csrfToken)
          response.products.orEmpty().forEach { product ->
            product.serial?.takeIf { it.isNotBlank() }?.let { serial -> batchProducts[serial] = product }
          }
          renderLogisticsActions(serials, response)
        }
        .onFailure {
          renderLogisticsActions(serials, MobileLogisticsContextResponse())
          addText(
            it.localizedMessage ?: "Champs logistique indisponibles, controle serveur conserve.",
            textSize = 13f,
            bold = true
          )
        }
    }
  }

  private fun renderLogisticsActions(
    serials: List<String>,
    context: MobileLogisticsContextResponse
  ) {
    addText("${serials.size} produit(s) en stock selectionne(s).", textSize = 16f, bold = true)
    val itemCustomEditorsBySerial = mutableMapOf<String, List<CustomFieldEditor>>()
    serials.forEach { serial ->
      val product = batchProducts[serial]
      val card = addCard()
      addText(serial, card, 15f, true)
      val productLabel = listOf(product?.productFamily.orEmpty(), product?.produit.orEmpty())
        .filter { it.isNotBlank() }
        .joinToString(" / ")
      addText(productLabel.ifBlank { "Produit non renseigne" }, card, 13f)
      addText("Client : ${product?.client.orEmpty().ifBlank { "non renseigne" }}", card, 13f)
      addText("Date : ${product?.dateFab.orEmpty()}  |  OF : ${product?.ordreFabrication.orEmpty()}", card, 13f)

      val specificFields = context.specificLogistiqueFieldsBySerial?.get(serial).orEmpty()
      if (specificFields.isNotEmpty()) {
        addText("Champs logistique du produit", card, 13f, true)
      }
      val values = context.customValues?.get(serial).orEmpty()
      itemCustomEditorsBySerial[serial] = specificFields.map { field ->
        addCustomFieldEditor(field, values[field.id.toString()].orEmpty(), card)
      }
    }

    addSection("Champs logistique du lot")
    val systemFields = context.logistiqueSystemFields.orEmpty().ifEmpty {
      listOf(SystemFieldDto("client", "Client", activeClientOptions))
    }
    val systemEditors = systemFields.map { field -> addSystemFieldEditor(field, serials, context) }
    val customEditors = context.logistiqueFields.orEmpty().map { field ->
      addCustomFieldEditor(field, commonCustomValue(serials, field.id, context), nativeContent, "Lot - ")
    }
    val orderNumberInput = addInput("Numero de commande")

    addButton("Creer un bundle", primary = true) {
      createBundleFromBatch(
        orderNumberInput.text?.toString().orEmpty(),
        systemValuesFromEditors(systemEditors),
        customValuesFromEditors(customEditors),
        logisticsItemsFromEditors(serials, customEditors, itemCustomEditorsBySerial)
      )
    }
    addButton("Expedier sans bundle", primary = true) {
      shipBatch(
        systemValuesFromEditors(systemEditors),
        customValuesFromEditors(customEditors),
        orderNumberInput.text?.toString().orEmpty(),
        logisticsItemsFromEditors(serials, customEditors, itemCustomEditorsBySerial)
      )
    }
    addButton("Retour scanner") { showScannerScreen(ScannerMode.LOGISTICS) }
  }
  private fun addSystemFieldEditor(
    field: SystemFieldDto,
    serials: List<String>,
    context: MobileLogisticsContextResponse
  ): SystemFieldEditor {
    val label = field.label.orEmpty().ifBlank { field.key }
    val existingValues = serials
      .map { productSystemValue(batchProducts[it], field.key).trim() }
      .filter { it.isNotBlank() }
      .distinct()
    val rawOptions = mutableListOf<String>()
    rawOptions.addAll(field.options.orEmpty())
    rawOptions.addAll(context.systemFieldOptions?.get(field.key).orEmpty())
    if (field.key == "client") {
      rawOptions.addAll(activeClientOptions)
      if (rawOptions.isEmpty() && existingValues.isEmpty()) {
        addText(
          "Aucun client configure dans les choix fixes. Ajoute les clients dans la personnalisation des champs fixes.",
          textSize = 13f,
          bold = true
        )
      }
    }
    rawOptions.addAll(existingValues)
    val selectedValue = commonSystemValue(serials, field.key)
    val options = cleanOptions(rawOptions)
    return if (options.isNotEmpty()) {
      SystemFieldEditor(
        field.key,
        spinner = addSpinner("$label pour le lot", listOf("") + options, selectedValue)
      )
    } else {
      SystemFieldEditor(field.key, input = addInput("$label pour le lot", selectedValue))
    }
  }

  private fun productSystemValue(product: ProductDto?, key: String): String {
    return when (key) {
      "client" -> product?.client.orEmpty()
      "emplacement" -> product?.emplacement.orEmpty()
      "date_fab" -> product?.dateFab.orEmpty()
      "ordre_fabrication" -> product?.ordreFabrication.orEmpty()
      else -> ""
    }
  }

  private fun commonSystemValue(serials: List<String>, key: String): String {
    val values = serials.map { productSystemValue(batchProducts[it], key).trim() }
    if (values.isEmpty() || values.any { it.isBlank() }) {
      return ""
    }
    return values.first().takeIf { value -> values.all { it == value } }.orEmpty()
  }

  private fun commonCustomValue(
    serials: List<String>,
    fieldId: Int,
    context: MobileLogisticsContextResponse
  ): String {
    val values = serials.map { serial ->
      context.customValues?.get(serial)?.get(fieldId.toString()).orEmpty().trim()
    }
    if (values.isEmpty() || values.any { it.isBlank() }) {
      return ""
    }
    return values.first().takeIf { value -> values.all { it == value } }.orEmpty()
  }

  private fun systemEditorValue(editor: SystemFieldEditor): String {
    return editor.spinner?.let { selected(it) }
      ?: editor.input?.text?.toString().orEmpty()
  }

  private fun systemValuesFromEditors(editors: List<SystemFieldEditor>): Map<String, String> {
    return editors.associate { it.key to systemEditorValue(it).trim() }
      .filterValues { it.isNotBlank() }
  }

  private fun customValuesFromEditors(editors: List<CustomFieldEditor>): Map<String, String> {
    return editors.associate { it.fieldId.toString() to customEditorValue(it).trim() }
      .filterValues { it.isNotBlank() }
  }

  private fun logisticsItemsFromEditors(
    serials: List<String>,
    batchEditors: List<CustomFieldEditor>,
    rowEditorsBySerial: Map<String, List<CustomFieldEditor>>
  ): List<MobileLogisticsItem> {
    val batchValues = customValuesFromEditors(batchEditors)
    return serials.map { serial ->
      MobileLogisticsItem(
        serial = serial,
        customFields = batchValues + customValuesFromEditors(rowEditorsBySerial[serial].orEmpty())
      )
    }
  }
  private fun createBundleFromBatch(
    orderNumber: String = "",
    systemFields: Map<String, String> = emptyMap(),
    customFields: Map<String, String> = emptyMap(),
    items: List<MobileLogisticsItem> = emptyList()
  ) {
    val serials = verifiedBatchSerials().ifEmpty { batchProducts.keys.toList() }
    if (serials.isEmpty()) {
      showLogisticsMessage("Aucun produit verifie dans le lot")
      return
    }
    val cleanOrderNumber = orderNumber.trim()
    if (cleanOrderNumber.isBlank()) {
      showLogisticsMessage("Numero de commande obligatoire")
      return
    }
    val cleanSystemFields = systemFields.mapValues { it.value.trim() }.filterValues { it.isNotBlank() }
    val cleanCustomFields = customFields.mapValues { it.value.trim() }.filterValues { it.isNotBlank() }
    val missingClients = missingClientSerials(serials, cleanSystemFields["client"].orEmpty())
    if (missingClients.isNotEmpty()) {
      showLogisticsMessage("Client obligatoire pour : ${missingClients.joinToString(", ")}")
      return
    }
    updateLastButton.isEnabled = false
    exportSiteButton.isEnabled = false
    showLogisticsMessage("Creation du bundle...")
    lifecycleScope.launch {
      val result = runCatching {
        withContext(Dispatchers.IO) {
          readJson(
            api().createBundle(
              BundleCreateRequest(
                csrfToken = activeCsrfToken,
                serials = serials,
                orderNumber = cleanOrderNumber,
                systemFields = cleanSystemFields,
                customFields = cleanCustomFields,
                items = items
              )
            ),
            BundleCreateResponse::class.java
          )
        }
      }
      result
        .onSuccess { response ->
          updateCsrf(response.csrfToken)
          renderScans()
          if (response.status == "ok") {
            finishBatchLot(
              "Bundle ${response.serial} cree (${response.count} produit(s), ${response.shipped} expedie(s)).\n${response.publicUrl}"
            )
          } else {
            showLogisticsMessage(response.message ?: "Creation du bundle impossible")
          }
        }
        .onFailure {
          renderScans()
          showLogisticsMessage(it.localizedMessage ?: "Creation du bundle impossible")
        }
    }
  }

  private fun shipBatch(
    systemFields: Map<String, String> = emptyMap(),
    customFields: Map<String, String> = emptyMap(),
    orderNumber: String = "",
    items: List<MobileLogisticsItem> = emptyList()
  ) {
    val serials = verifiedBatchSerials().ifEmpty { batchProducts.keys.toList() }
    if (serials.isEmpty()) {
      showLogisticsMessage("Aucun produit verifie dans le lot")
      return
    }
    val cleanOrderNumber = orderNumber.trim()
    if (cleanOrderNumber.isBlank()) {
      showLogisticsMessage("Numero de commande obligatoire")
      return
    }
    val cleanSystemFields = systemFields.mapValues { it.value.trim() }.filterValues { it.isNotBlank() }
    val cleanCustomFields = customFields.mapValues { it.value.trim() }.filterValues { it.isNotBlank() }
    val missingClients = missingClientSerials(serials, cleanSystemFields["client"].orEmpty())
    if (missingClients.isNotEmpty()) {
      showLogisticsMessage("Client obligatoire pour : ${missingClients.joinToString(", ")}")
      return
    }
    updateLastButton.isEnabled = false
    exportSiteButton.isEnabled = false
    showLogisticsMessage("Expedition...")
    lifecycleScope.launch {
      val result = runCatching {
        withContext(Dispatchers.IO) {
          readJson(
            api().shipProducts(
              ShipRequest(
                csrfToken = activeCsrfToken,
                serials = serials,
                orderNumber = cleanOrderNumber,
                systemFields = cleanSystemFields,
                customFields = cleanCustomFields,
                items = items
              )
            ),
            ShipResponse::class.java
          )
        }
      }
      result
        .onSuccess { response ->
          updateCsrf(response.csrfToken)
          renderScans()
          if (response.status == "ok") {
            finishBatchLot("${response.shipped} produit(s) expedie(s) pour la commande $cleanOrderNumber.")
          } else {
            showLogisticsMessage(response.message ?: "Expedition impossible")
          }
        }
        .onFailure {
          renderScans()
          showLogisticsMessage(it.localizedMessage ?: "Expedition impossible")
        }
    }
  }

  private fun missingClientSerials(serials: List<String>, client: String): List<String> {
    if (client.trim().isNotBlank()) {
      return emptyList()
    }
    return serials.filter { serial -> batchProducts[serial]?.client.orEmpty().trim().isBlank() }
  }

  private suspend fun saveLogisticsClientIfNeeded(
    serials: List<String>,
    client: String,
    startCsrf: String
  ): String {
    val cleanClient = client.trim()
    if (cleanClient.isBlank()) {
      return startCsrf
    }
    var csrf = startCsrf
    serials.forEach { serial ->
      val product = batchProducts[serial] ?: return@forEach
      val response = readJson(
        api().saveProduct(
          SaveProductRequest(
            csrfToken = csrf,
            serial = serial,
            produit = product.produit.orEmpty(),
            produitSelect = product.produit.orEmpty(),
            sousEnsembleId = product.sousEnsembleId,
            productFamilyId = product.productFamilyId,
            statut = product.statut.orEmpty(),
            emplacement = product.emplacement.orEmpty(),
            client = cleanClient,
            dateFab = product.dateFab.orEmpty(),
            ordreFabrication = product.ordreFabrication.orEmpty(),
            commentaire = product.commentaire.orEmpty()
          )
        ),
        MobileDashboardResponse::class.java
      )
      csrf = response.csrfToken ?: csrf
      response.product?.let { updated -> batchProducts[serial] = updated }
    }
    return csrf
  }

  private fun showLogisticsMessage(message: String) {
    if (webPanel.visibility == View.VISIBLE) {
      addText(message, textSize = 15f, bold = true)
    }
    scanStatus.text = message
  }

  private fun verifyLogisticsBatch() {
    if (scans.isEmpty()) {
      scanStatus.text = "Aucun scan logistique a verifier"
      return
    }
    if (activeSiteUrl.isBlank()) {
      showLoginScreen("Connecte-toi pour verifier le stock")
      return
    }

    updateLastButton.isEnabled = false
    exportSiteButton.isEnabled = false
    scanStatus.text = "Verification stock..."

    lifecycleScope.launch {
      val result = runCatching {
        withContext(Dispatchers.IO) {
          scans.map { scan ->
            val check = readJson(api().checkScan(scan.serial), ScanCheckResponse::class.java)
            scan to check
          }
        }
      }

      result
        .onSuccess { checks ->
          batchProducts.clear()
          batchRejectedReasons.clear()
          batchNeedsAssignmentSerials = emptySet()

          checks.forEach { (scan, check) ->
            val product = check.product
            val serial = product?.serial?.takeIf { it.isNotBlank() } ?: scan.serial
            when {
              product == null || check.status == "new" -> {
                batchRejectedReasons[scan.serial] = "$serial : introuvable"
              }
              check.status == "trashed" -> {
                batchRejectedReasons[scan.serial] = "$serial : dans la corbeille"
              }
              !product.statut.orEmpty().equals(
                check.finishedManufacturingStatus?.takeIf { it.isNotBlank() } ?: finishedManufacturingStatus,
                ignoreCase = true
              ) -> {
                val statut = product.statut.orEmpty().ifBlank { "vide" }
                val expected = check.finishedManufacturingStatus?.takeIf { it.isNotBlank() } ?: finishedManufacturingStatus
                batchRejectedReasons[scan.serial] =
                  "$serial : fiche fin fabrication non validee (statut $statut, attendu $expected)"
              }
              !product.emplacement.orEmpty().equals(
                check.stockStatus?.takeIf { it.isNotBlank() } ?: stockLocation,
                ignoreCase = true
              ) -> {
                val emplacement = product.emplacement.orEmpty().ifBlank { "vide" }
                val statut = product.statut.orEmpty().ifBlank { "vide" }
                val expected = check.stockStatus?.takeIf { it.isNotBlank() } ?: stockLocation
                batchRejectedReasons[scan.serial] =
                  "$serial : pas en stock (emplacement $emplacement, attendu $expected, statut $statut)"
              }
              else -> {
                batchProducts[scan.serial] = product
              }
            }
          }

          batchRejectedSerials = batchRejectedReasons.keys.toSet()
          batchStage = if (verifiedBatchSerials().isEmpty()) BatchStage.SCANNING else BatchStage.VERIFIED
          currentIndex = scans.lastIndex
          saveScans()
          renderScans()

          val validCount = verifiedBatchSerials().size
          val rejectedCount = batchRejectedReasons.size
          scanStatus.text = "$validCount produit(s) en stock, $rejectedCount ecarte(s)."
          if (batchRejectedReasons.isNotEmpty()) {
            val dialog = AlertDialog.Builder(this@MainActivity)
              .setTitle("Produits non disponibles")
              .setMessage(batchRejectedReasons.values.joinToString("\n"))
            if (validCount > 0) {
              dialog
                .setNegativeButton("Voir liste", null)
                .setPositiveButton("Actions logistique") { _, _ -> showLogisticsActions() }
            } else {
              dialog.setPositiveButton("OK", null)
            }
            dialog.show()
          } else if (validCount > 0) {
            showLogisticsActions()
          }
        }
        .onFailure {
          renderScans()
          scanStatus.text = it.localizedMessage ?: "Verification stock impossible"
        }
    }
  }

  private fun verifyScannedBatch() {
    if (scans.isEmpty()) {
      scanStatus.text = "Aucun scan a verifier"
      return
    }
    if (activeSiteUrl.isBlank()) {
      showLoginScreen("Connecte-toi pour verifier la liste")
      return
    }

    updateLastButton.isEnabled = false
    exportSiteButton.isEnabled = false
    scanStatus.text = "Verification en base..."

    lifecycleScope.launch {
      val result = runCatching {
        withContext(Dispatchers.IO) {
          scans.map { scan ->
            val check = readJson(api().checkScan(scan.serial), ScanCheckResponse::class.java)
            scan to check
          }
        }
      }

      result
        .onSuccess { checks ->
          val acceptedChecks = checks.filter { (_, check) ->
            check.product != null && check.status != "new" && check.status != "trashed"
          }
          val rejected = checks.filterNot { (_, check) ->
            check.product != null && check.status != "new" && check.status != "trashed"
          }

          batchProducts.clear()
          acceptedChecks.forEach { (scan, check) ->
            check.product?.let { batchProducts[scan.serial] = it }
          }
          batchRejectedSerials = rejected.map { it.first.serial }.toSet()
          batchNeedsAssignmentSerials = acceptedChecks
            .filter { (_, check) -> check.needsProductType || check.status == "unassigned" }
            .map { it.first.serial }
            .toSet()

          currentIndex = scans.lastIndex
          batchStage = if (verifiedBatchSerials().isEmpty()) BatchStage.SCANNING else BatchStage.VERIFIED
          saveScans()
          renderScans()

          val rejectedSerials = batchRejectedSerials.toList()
          val assignmentCount = batchNeedsAssignmentSerials.size
          scanStatus.text = "${verifiedBatchSerials().size} numero(s) trouve(s), $assignmentCount a affecter, ${rejectedSerials.size} ecarte(s)."
          if (rejectedSerials.isNotEmpty()) {
            AlertDialog.Builder(this@MainActivity)
              .setTitle("Numeros ecartes")
              .setMessage(rejectedSerials.joinToString("\n"))
              .setPositiveButton("OK", null)
              .show()
          }
        }
        .onFailure {
          renderScans()
          scanStatus.text = it.localizedMessage ?: "Verification impossible"
        }
    }
  }

  private fun continueVerifiedBatch() {
    val validSerials = verifiedBatchSerials()
    if (validSerials.isEmpty()) {
      scanStatus.text = "Aucun numero valide dans ce lot"
      return
    }
    val toAssign = validSerials.filter { it in batchNeedsAssignmentSerials }
    if (toAssign.isNotEmpty()) {
      showBatchAssignmentScreen(toAssign)
    } else {
      batchStage = BatchStage.ASSIGNED
      renderScans()
      startBatchQuality()
    }
  }

  private fun verifiedBatchSerials(): List<String> {
    return scans
      .map { it.serial }
      .distinct()
      .filter { it !in batchRejectedSerials && batchProducts.containsKey(it) }
  }

  private fun assignedBatchSerials(): List<String> {
    return verifiedBatchSerials().filter { it !in batchNeedsAssignmentSerials }
  }

  private fun showBatchAssignmentScreen(serialsToAssign: List<String>) {
    val cleanSerials = serialsToAssign.distinct()
    loadNativeScreen(
      "Affectation Produit / sous-ensemble",
      { showBatchAssignmentScreen(cleanSerials) },
      MobileDashboardResponse::class.java,
      { it.dashboard("") }
    ) { response ->
      updateCsrf(response.csrfToken)
      addText("Affecte les numeros non definis avant de lancer le controle qualite.", textSize = 15f, bold = true)
      val categories = productCategoryOptions(response)
      val families = productFamilyOptions(response, categories)
      val familyChoices = listOf("") + families.map { it.name }
      val editors = linkedMapOf<String, ProductAssignmentEditor>()
      val lotFamilySpinner = addSpinner("Produit pour tout le lot", familyChoices, "")
      val lotSpinner = addSpinner("Sous-ensemble pour tout le lot", listOf(""), "")
      bindProductCategorySpinners(lotFamilySpinner, lotSpinner, families, categories, "")
      addButton("Appliquer a toute la liste", primary = true) {
        val lotProduct = selected(lotSpinner)
        if (lotProduct.isBlank()) {
          addText("Choisis d'abord un sous-ensemble pour le lot.", textSize = 15f, bold = true)
          return@addButton
        }
        val category = categories.firstOrNull { it.nom == lotProduct }
        editors.values.forEach { editor ->
          category?.familyId?.let { familyId ->
            val familyName = families.firstOrNull { it.id == familyId }?.name.orEmpty()
            setSpinnerSelection(editor.familySpinner, familyName)
          }
          setSpinnerSelection(editor.productSpinner, lotProduct)
        }
      }
      cleanSerials.forEach { serial ->
        val card = addCard()
        addText(serial, card, 16f, true)
        val familySpinner = addSpinner("Produit", familyChoices, "", card)
        val productSpinner = addSpinner("Sous-ensemble", listOf(""), "", card)
        bindProductCategorySpinners(familySpinner, productSpinner, families, categories, "")
        editors[serial] = ProductAssignmentEditor(familySpinner, productSpinner)
      }
      addButton("Enregistrer les affectations", primary = true) {
        saveBatchAssignments(editors, categories)
      }
      addButton("Retour scanner") { showScannerScreen() }
    }
  }

  private fun saveBatchAssignments(
    editors: Map<String, ProductAssignmentEditor>,
    categories: List<ProductCategoryDto>
  ) {
    val missingSerials = editors
      .filter { (_, editor) -> selected(editor.productSpinner).trim().isBlank() }
      .keys
      .toList()
    if (missingSerials.isNotEmpty()) {
      addText("Renseigne le sous-ensemble pour : ${missingSerials.joinToString(", ")}", textSize = 15f, bold = true)
      return
    }

    val items = editors.map { (serial, spinner) ->
      val product = selected(spinner.productSpinner).trim()
      SaveScanItem(
        serial = serial,
        produit = product,
        sousEnsembleId = categoryIdForName(categories, product),
        statut = qualityInProgressStatus,
        dateFab = todayForProduct()
      )
    }

    lifecycleScope.launch {
      val result = runCatching {
        withContext(Dispatchers.IO) {
          readJson(
            api().saveScan(
              SaveScanRequest(
                csrfToken = activeCsrfToken,
                items = items
              )
            ),
            SaveScanResponse::class.java
          )
        }
      }

      result
        .onSuccess { response ->
          updateCsrf(response.csrfToken)
          val alerted = response.results.count { it.status == "alerted" }
          val refused = response.results.count { it.status != "saved" && it.status != "alerted" }
          val savedSerials = response.results
            .filter { it.status == "saved" }
            .mapNotNull { it.serial }
            .toSet()
          val alertedSerials = response.results
            .filter { it.status == "alerted" }
            .mapNotNull { it.serial }
            .toSet()

          response.results
            .filter { it.status == "saved" && it.product != null && !it.serial.isNullOrBlank() }
            .forEach { result ->
              batchProducts[result.serial!!] = result.product!!
            }
          batchNeedsAssignmentSerials = batchNeedsAssignmentSerials - savedSerials - alertedSerials
          batchRejectedSerials = batchRejectedSerials + alertedSerials
          batchStage = if (assignedBatchSerials().isEmpty()) BatchStage.VERIFIED else BatchStage.ASSIGNED
          saveScans()
          renderScans()

          val message = "${response.saved} affecte(s), $alerted alerte(s), $refused refuse(s)."
          scanStatus.text = message
          val qcSerials = assignedBatchSerials()
          if (qcSerials.isEmpty()) {
            AlertDialog.Builder(this@MainActivity)
              .setTitle("Affectation terminee")
              .setMessage(message)
              .setPositiveButton("Retour scanner") { _, _ -> showScannerScreen() }
              .show()
          } else {
            AlertDialog.Builder(this@MainActivity)
              .setTitle("Affectation terminee")
              .setMessage("$message\nPasser au controle qualite etape 1 ?")
              .setNegativeButton("Quitter") { _, _ -> showMenuScreen() }
              .setPositiveButton("Controle etape 1") { _, _ -> showQualityScreen(batchSerials = qcSerials) }
              .show()
          }
        }
        .onFailure {
          addText(it.localizedMessage ?: "Affectation impossible", textSize = 15f, bold = true)
        }
    }
  }

  private fun startBatchQuality() {
    val serials = assignedBatchSerials()
    if (serials.isEmpty()) {
      scanStatus.text = "Aucun produit affecte a controler"
      return
    }
    showQualityScreen(batchSerials = serials)
  }

  private fun renderScans() {
    val count = scans.size
    val validCount = verifiedBatchSerials().size
    val rejectedCount = batchRejectedSerials.size
    countText.text = if (scannerMode == ScannerMode.LOGISTICS) {
      when {
        batchStage == BatchStage.SCANNING -> "$count scan(s) logistique"
        rejectedCount > 0 -> "$validCount en stock / $rejectedCount ecarte(s)"
        else -> "$validCount en stock"
      }
    } else {
      when {
        batchStage == BatchStage.SCANNING -> if (count <= 1) "$count scan" else "$count scans"
        rejectedCount > 0 -> "$validCount valide(s) / $rejectedCount ecarte(s)"
        else -> "$validCount valide(s)"
      }
    }
    updateLastButton.isEnabled = scans.isNotEmpty()
    exportSiteButton.isEnabled = if (scannerMode == ScannerMode.LOGISTICS) {
      scans.isNotEmpty()
    } else {
      batchStage != BatchStage.SCANNING
    }
    if (scannerMode == ScannerMode.LOGISTICS) {
      when (batchStage) {
        BatchStage.SCANNING -> {
          updateLastButton.text = "Verifier stock"
          exportSiteButton.text = "Quitter lot"
        }
        BatchStage.VERIFIED,
        BatchStage.ASSIGNED -> {
          updateLastButton.text = "Creer / expedier"
          exportSiteButton.text = "Quitter lot"
        }
      }
    } else {
      when (batchStage) {
        BatchStage.SCANNING -> {
          updateLastButton.text = "Verifier la liste"
          exportSiteButton.text = "Quitter lot"
        }
        BatchStage.VERIFIED -> {
          updateLastButton.text = "Continuer"
          exportSiteButton.text = "Quitter lot"
        }
        BatchStage.ASSIGNED -> {
          updateLastButton.text = "Controle qualite"
          exportSiteButton.text = "Quitter lot"
        }
      }
    }
    lastSerialText.text = if (scans.isEmpty()) {
      if (scannerMode == ScannerMode.LOGISTICS) "Lot logistique" else "Tableau des numeros"
    } else {
      val title = if (scannerMode == ScannerMode.LOGISTICS) "Lot logistique" else "Tableau des numeros"
      "$title - dernier : ${scans.last().serial}"
    }
    renderSerialTable()
  }

  private fun renderSerialTable() {
    serialTable.removeAllViews()
    val columns = 2
    val rowCount = maxOf(1, (scans.size + columns - 1) / columns)

    for (rowIndex in 0 until rowCount) {
      val row = LinearLayout(this).apply {
        orientation = LinearLayout.HORIZONTAL
        layoutParams = LinearLayout.LayoutParams(
          ViewGroup.LayoutParams.MATCH_PARENT,
          ViewGroup.LayoutParams.WRAP_CONTENT
        ).apply {
          topMargin = if (rowIndex == 0) 0 else dp(6)
        }
      }

      for (columnIndex in 0 until columns) {
        val cellIndex = rowIndex * columns + columnIndex
        val scan = scans.getOrNull(cellIndex)
        val serial = scan?.serial.orEmpty()
        val product = batchProducts[serial]
        val rejectedReason = batchRejectedReasons[serial]
        val cellText = when {
          scan == null -> "-"
          scannerMode == ScannerMode.LOGISTICS && product != null -> {
            val statut = product.statut.orEmpty().ifBlank { "Statut vide" }
            "${scan.serial}\nStock - $statut"
          }
          scannerMode == ScannerMode.LOGISTICS && rejectedReason != null -> {
            "${scan.serial}\nEcarte"
          }
          else -> scan.serial
        }
        val cellColor = when {
          scannerMode == ScannerMode.LOGISTICS && product != null ->
            ContextCompat.getColor(this@MainActivity, R.color.apsys_green)
          scannerMode == ScannerMode.LOGISTICS && rejectedReason != null ->
            ContextCompat.getColor(this@MainActivity, R.color.apsys_orange)
          else -> ContextCompat.getColor(this@MainActivity, R.color.apsys_text)
        }
        val cell = TextView(this).apply {
          text = cellText
          gravity = Gravity.CENTER
          minHeight = dp(42)
          setTextColor(cellColor)
          textSize = if (scannerMode == ScannerMode.LOGISTICS) 13f else 14f
          setBackgroundResource(R.drawable.control_background)
          layoutParams = LinearLayout.LayoutParams(
            0,
            ViewGroup.LayoutParams.WRAP_CONTENT,
            1f
          ).apply {
            if (columnIndex == 1) {
              marginStart = dp(6)
            }
          }
        }
        row.addView(cell)
      }

      serialTable.addView(row)
    }
  }

  private fun playGoodScanFeedback() {
    toneGenerator.startTone(ToneGenerator.TONE_PROP_BEEP, 120)
    goodScanFlash.animate().cancel()
    goodScanFlash.visibility = View.VISIBLE
    goodScanFlash.alpha = 0.75f
    goodScanFlash.animate()
      .alpha(0f)
      .setDuration(450L)
      .withEndAction {
        goodScanFlash.visibility = View.GONE
      }
      .start()
  }

  private fun loginToSite(siteUrl: String, username: String, password: String) {
    val baseUrl = if (BuildConfig.DEBUG) siteUrl else BuildConfig.API_BASE_URL
    if (baseUrl.isBlank() || username.isBlank() || password.isBlank()) {
      loginStatus.text = if (BuildConfig.DEBUG) {
        "URL, identifiant et mot de passe requis"
      } else {
        "Identifiant et mot de passe requis"
      }
      return
    }

    loginButton.isEnabled = false
    loginStatus.text = "Connexion en cours..."

    lifecycleScope.launch {
      val result = runCatching {
        withContext(Dispatchers.IO) {
          ApiClient.clearCookies()
          val api = ApiClient.create(baseUrl)
          parseJson(
            readSiteResponse(api.login(LoginRequest(username, password))),
            SessionResponse::class.java
          )
        }
      }

      loginButton.isEnabled = true
      result
        .onSuccess { session ->
          activeSiteUrl = ApiClient.normalizeBaseUrl(baseUrl)
          activeCsrfToken = session.csrfToken
          activeUsername = session.user.username
          activePassword = password
          activeRole = session.user.role
          prefs.edit().apply {
            if (BuildConfig.DEBUG) {
              putString("site_url", activeSiteUrl)
            } else {
              remove("site_url")
            }
            putString("site_username", activeUsername)
          }.apply()
          setSpinnerItems(productSpinner, session.categories.ifEmpty { fallbackProducts })
          activeStatuses = session.statuses.ifEmpty { fallbackStatuses }
          activeClientOptions = cleanOptions(session.systemFieldOptions?.get("client"))
          showAtelierHomeScreen()
        }
        .onFailure { error ->
          loginStatus.text = error.localizedMessage ?: "Connexion impossible"
        }
    }
  }

  private fun exportScansToSite() {
    if (scans.isEmpty()) {
      scanStatus.text = "Aucun scan a exporter"
      return
    }
    if (activeSiteUrl.isBlank() || activeUsername.isBlank() || activePassword.isBlank()) {
      showLoginScreen("Reconnecte-toi pour exporter")
      return
    }

    exportSiteButton.isEnabled = false
    scanStatus.text = "Envoi de la liste au site..."

    lifecycleScope.launch {
      val result = runCatching {
        withContext(Dispatchers.IO) {
          ApiClient.clearCookies()
          val api = ApiClient.create(activeSiteUrl)
          val session = parseJson(
            readSiteResponse(api.login(LoginRequest(activeUsername, activePassword))),
            SessionResponse::class.java
          )
          activeCsrfToken = session.csrfToken
          activeClientOptions = cleanOptions(session.systemFieldOptions?.get("client"))
          parseJson(
            readSiteResponse(
              api.saveScan(
                SaveScanRequest(
                  csrfToken = session.csrfToken,
                  items = scans.map {
                    SaveScanItem(
                      serial = it.serial,
                      produit = it.produit,
                      statut = it.statut,
                      client = it.client,
                      dateFab = it.dateFab,
                      commentaire = it.commentaire
                    )
                  }
                )
              )
            ),
            SaveScanResponse::class.java
          )
        }
      }

      exportSiteButton.isEnabled = scans.isNotEmpty()
      result
        .onSuccess { response ->
          activeCsrfToken = response.csrfToken ?: activeCsrfToken
          val alerted = response.results.count { it.status == "alerted" }
          val refused = response.results.count { it.status != "saved" && it.status != "alerted" }
          scanStatus.text = "Site : ${response.saved} enregistres, $alerted alertes, $refused refuses"
        }
        .onFailure { error ->
          scanStatus.text = error.localizedMessage ?: "Envoi site impossible"
        }
    }
  }

  private fun api(): ApsysApi {
    if (BuildConfig.OFFLINE_DEMO) {
      throw IllegalStateException("Mode ultra debug : aucun serveur API n'est utilise")
    }
    if (activeSiteUrl.isBlank()) {
      throw IllegalStateException("Connexion requise")
    }
    return ApiClient.create(activeSiteUrl)
  }

  private fun updateCsrf(token: String?) {
    if (!token.isNullOrBlank()) {
      activeCsrfToken = token
    }
  }

  private fun <T> readJson(response: Response<ResponseBody>, type: Class<T>): T {
    return parseJson(readSiteResponse(response), type)
  }

  private fun <T> loadNativeScreen(
    title: String,
    reload: () -> Unit,
    type: Class<T>,
    call: suspend (ApsysApi) -> Response<ResponseBody>,
    render: (T) -> Unit
  ) {
    showNativeLoading(title, reload)
    lifecycleScope.launch {
      val result = runCatching {
        withContext(Dispatchers.IO) {
          readJson(call(api()), type)
        }
      }

      nativeContent.removeAllViews()
      result
        .onSuccess { render(it) }
        .onFailure { addText(it.localizedMessage ?: "Action impossible", textSize = 15f, bold = true) }
    }
  }

  private fun showNativeLoading(title: String, reload: () -> Unit) {
    currentNativeScreen = reload
    stopCamera()
    loginPanel.visibility = View.GONE
    menuPanel.visibility = View.GONE
    scannerPanel.visibility = View.GONE
    webPanel.visibility = View.VISIBLE
    webHeaderBar.visibility = View.GONE
    mobileTabBar.visibility = View.VISIBLE
    webTitleText.text = title
    useNativeDefaultLayout()
    nativeContent.removeAllViews()
    addText("Chargement...", textSize = 15f, bold = true)
  }

  private fun useNativeDefaultLayout() {
    webPanel.setBackgroundColor(ContextCompat.getColor(this, R.color.apsys_background))
    nativeContent.setBackgroundColor(ContextCompat.getColor(this, R.color.apsys_background))
    nativeContent.setPadding(dp(16), dp(18), dp(16), dp(118))
  }

  private fun useNativeHomeLayout() {
    webPanel.setBackgroundColor(ContextCompat.getColor(this, R.color.apsys_blue))
    nativeContent.setBackgroundColor(ContextCompat.getColor(this, R.color.apsys_blue))
    nativeContent.setPadding(0, 0, 0, 0)
  }

  private fun showScannerModePicker() {
    stopCamera()
    currentNativeScreen = { showScannerModePicker() }
    loginPanel.visibility = View.GONE
    menuPanel.visibility = View.GONE
    scannerPanel.visibility = View.GONE
    webPanel.visibility = View.VISIBLE
    webHeaderBar.visibility = View.GONE
    mobileTabBar.visibility = View.VISIBLE
    webTitleText.text = "Scanner"
    nativeContent.removeAllViews()
    nativeContent.setPadding(0, 0, 0, 0)
    webPanel.setBackgroundColor(ContextCompat.getColor(this, R.color.apsys_background))
    nativeContent.setBackgroundColor(ContextCompat.getColor(this, R.color.apsys_background))

    addScannerModeHeader()

    val body = LinearLayout(this).apply {
      orientation = LinearLayout.VERTICAL
      minimumHeight = resources.displayMetrics.heightPixels - dp(120)
      setBackgroundColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_background))
      setPadding(dp(26), dp(22), dp(26), dp(116))
    }
    nativeContent.addView(
      body,
      LinearLayout.LayoutParams(
        ViewGroup.LayoutParams.MATCH_PARENT,
        ViewGroup.LayoutParams.WRAP_CONTENT
      )
    )

    addText("Que voulez-vous scanner ?", body, 19f, true).apply {
      setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_text))
      setPadding(0, 0, 0, dp(4))
    }
    addText(
      "Choisissez le mode adapté à votre poste. La liste de scan en cours est propre à chaque mode.",
      body,
      13f,
      false
    ).apply {
      setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_muted))
      setLineSpacing(0f, 1.18f)
      setPadding(0, 0, 0, dp(22))
    }

    addScannerModeCard(
      parent = body,
      icon = "▣",
      eyebrow = "LOT DE FABRICATION",
      title = "Scan production",
      description = "Scanner le lot atelier, vérifier les numéros, affecter le type, lancer les contrôles qualité puis la mise en stock.",
      iconBackground = R.drawable.atelier_mode_icon_production
    ) {
      showScannerScreen(ScannerMode.PRODUCTION_BATCH)
    }
    addScannerModeCard(
      parent = body,
      icon = "■",
      eyebrow = "STOCK → EXPÉDITION",
      title = "Scan logistique",
      description = "Vérifier les produits en stock, préparer l’expédition, créer un bundle et expédier.",
      iconBackground = R.drawable.atelier_mode_icon_logistics
    ) {
      showScannerScreen(ScannerMode.LOGISTICS)
    }

    if (BuildConfig.OFFLINE_DEMO) {
      addText(
        "ⓘ  Mode ultra debug actif : données simulées, sans NAS ni API.",
        body,
        12f,
        false
      ).apply {
        setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_muted))
        setPadding(dp(4), dp(10), 0, 0)
      }
    }
  }

  private fun addScannerModeHeader() {
    val header = LinearLayout(this).apply {
      orientation = LinearLayout.HORIZONTAL
      gravity = Gravity.CENTER_VERTICAL
      minimumHeight = dp(120)
      setBackgroundResource(R.drawable.atelier_home_header_background)
      setPadding(dp(26), dp(28), dp(26), dp(16))
    }
    nativeContent.addView(
      header,
      LinearLayout.LayoutParams(
        ViewGroup.LayoutParams.MATCH_PARENT,
        ViewGroup.LayoutParams.WRAP_CONTENT
      )
    )

    header.addView(TextView(this).apply {
      text = "‹"
      gravity = Gravity.CENTER
      textSize = 34f
      setTypeface(typeface, Typeface.BOLD)
      setTextColor(ContextCompat.getColor(this@MainActivity, android.R.color.white))
      setBackgroundResource(R.drawable.atelier_mode_back_button)
      setOnClickListener { showAtelierHomeScreen() }
    }, LinearLayout.LayoutParams(dp(40), dp(40)).apply { rightMargin = dp(14) })

    val titles = LinearLayout(this).apply {
      orientation = LinearLayout.VERTICAL
      gravity = Gravity.CENTER_VERTICAL
    }
    header.addView(titles, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
    addText("Scanner un QR", titles, 18f, true).apply {
      setPadding(0, 0, 0, 0)
      setTextColor(ContextCompat.getColor(this@MainActivity, android.R.color.white))
    }
    addText("CHOISIR LE MODE", titles, 10f, true).apply {
      letterSpacing = 0.18f
      setPadding(0, dp(2), 0, 0)
      setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_gold_light))
    }

    if (BuildConfig.OFFLINE_DEMO) {
      header.addView(TextView(this).apply {
        text = "• DÉMO"
        gravity = Gravity.CENTER
        textSize = 10f
        setTypeface(typeface, Typeface.BOLD)
        setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_gold_light))
        setBackgroundResource(R.drawable.atelier_demo_badge)
      }, LinearLayout.LayoutParams(dp(58), dp(26)))
    }
  }

  private fun addScannerModeCard(
    parent: LinearLayout,
    icon: String,
    eyebrow: String,
    title: String,
    description: String,
    iconBackground: Int,
    onClick: () -> Unit
  ) {
    val card = LinearLayout(this).apply {
      orientation = LinearLayout.HORIZONTAL
      gravity = Gravity.CENTER_VERTICAL
      isClickable = true
      isFocusable = true
      minimumHeight = dp(150)
      setPadding(dp(20), dp(18), dp(18), dp(18))
      setBackgroundResource(R.drawable.atelier_mode_card_background)
      setOnClickListener { onClick() }
    }
    parent.addView(
      card,
      LinearLayout.LayoutParams(
        ViewGroup.LayoutParams.MATCH_PARENT,
        ViewGroup.LayoutParams.WRAP_CONTENT
      ).apply { bottomMargin = dp(16) }
    )

    card.addView(TextView(this).apply {
      text = icon
      gravity = Gravity.CENTER
      textSize = 22f
      setTypeface(typeface, Typeface.BOLD)
      setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_orange))
      setBackgroundResource(iconBackground)
    }, LinearLayout.LayoutParams(dp(54), dp(54)).apply { rightMargin = dp(14) })

    val texts = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
    card.addView(texts, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
    addText(eyebrow, texts, 10f, true).apply {
      letterSpacing = 0.16f
      setPadding(0, 0, 0, dp(2))
      setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_orange))
    }
    addText(title, texts, 19f, true).apply {
      setPadding(0, 0, 0, dp(10))
      setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_text))
    }
    addText(description, texts, 13f, false).apply {
      setPadding(0, 0, 0, 0)
      setLineSpacing(0f, 1.18f)
      setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_muted))
    }

    card.addView(TextView(this).apply {
      text = "›"
      gravity = Gravity.CENTER
      textSize = 30f
      setTypeface(typeface, Typeface.BOLD)
      setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_muted))
      alpha = 0.42f
    }, LinearLayout.LayoutParams(dp(22), ViewGroup.LayoutParams.MATCH_PARENT))
  }
  private fun addHomeHeader() {
    val header = LinearLayout(this).apply {
      orientation = LinearLayout.VERTICAL
      minimumHeight = dp(198)
      setBackgroundResource(R.drawable.atelier_home_header_background)
      setPadding(dp(16), dp(24), dp(16), dp(22))
    }
    nativeContent.addView(
      header,
      LinearLayout.LayoutParams(
        ViewGroup.LayoutParams.MATCH_PARENT,
        ViewGroup.LayoutParams.WRAP_CONTENT
      )
    )

    val brandRow = LinearLayout(this).apply {
      orientation = LinearLayout.HORIZONTAL
      gravity = Gravity.CENTER_VERTICAL
    }
    header.addView(brandRow, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(44)))

    brandRow.addView(TextView(this).apply {
      text = "innled"
      textSize = 21f
      setTypeface(typeface, Typeface.BOLD)
      setTextColor(ContextCompat.getColor(this@MainActivity, android.R.color.white))
    })
    brandRow.addView(TextView(this).apply {
      text = "QR"
      textSize = 9f
      setTypeface(typeface, Typeface.BOLD)
      setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_gold_light))
      setPadding(dp(8), dp(2), 0, 0)
    })
    brandRow.addView(View(this), LinearLayout.LayoutParams(0, 1, 1f))
    brandRow.addView(TextView(this).apply {
      text = "◔"
      gravity = Gravity.CENTER
      textSize = 19f
      setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_gold_light))
      setBackgroundResource(R.drawable.atelier_moon_badge)
    }, LinearLayout.LayoutParams(dp(42), dp(42)))

    addText("FOCUS DU JOUR", header, 11f, true).apply {
      letterSpacing = 0.18f
      setPadding(0, dp(14), 0, dp(3))
      setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_gold_light))
    }
    addText("Pensez à renseigner les contrôles\nqualité !", header, 21f, true).apply {
      setLineSpacing(0f, 1.05f)
      setTextColor(ContextCompat.getColor(this@MainActivity, android.R.color.white))
    }
  }

  private fun addHomeScanCard(parent: LinearLayout) {
    val card = LinearLayout(this).apply {
      orientation = LinearLayout.HORIZONTAL
      gravity = Gravity.CENTER_VERTICAL
      isClickable = true
      isFocusable = true
      minimumHeight = dp(82)
      setPadding(dp(18), dp(14), dp(18), dp(14))
      setBackgroundResource(R.drawable.atelier_home_scan_background)
      setOnClickListener { showScannerModePicker() }
    }
    parent.addView(
      card,
      LinearLayout.LayoutParams(
        ViewGroup.LayoutParams.MATCH_PARENT,
        ViewGroup.LayoutParams.WRAP_CONTENT
      ).apply { bottomMargin = dp(20) }
    )

    card.addView(TextView(this).apply {
      text = "▣"
      gravity = Gravity.CENTER
      textSize = 20f
      setTypeface(typeface, Typeface.BOLD)
      setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_blue))
      setBackgroundResource(R.drawable.atelier_home_icon_badge)
    }, LinearLayout.LayoutParams(dp(52), dp(52)).apply { rightMargin = dp(16) })

    val texts = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
    card.addView(texts, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
    addText("Scanner un QR", texts, 17f, true).apply {
      setPadding(0, 0, 0, 0)
      setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_blue))
    }
    addText("Ouvrir un produit instantanément", texts, 11f, false).apply {
      setPadding(0, 0, 0, 0)
      setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_blue))
      alpha = 0.72f
    }
  }

  private fun addHomeSectionLabel(title: String, parent: LinearLayout) {
    addText(title, parent, 11f, true).apply {
      letterSpacing = 0.18f
      setPadding(dp(4), 0, 0, dp(8))
      setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_taupe))
    }
  }

  private fun addHomeStatGrid(parent: LinearLayout, items: List<HomeStatItem>) {
    items.chunked(2).forEachIndexed { rowIndex, rowItems ->
      val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
      parent.addView(
        row,
        LinearLayout.LayoutParams(
          ViewGroup.LayoutParams.MATCH_PARENT,
          ViewGroup.LayoutParams.WRAP_CONTENT
        ).apply { if (rowIndex > 0) topMargin = dp(12) }
      )
      rowItems.forEachIndexed { index, item ->
        row.addView(
          homeStatCell(item),
          LinearLayout.LayoutParams(0, dp(84), 1f).apply {
            if (index > 0) leftMargin = dp(14)
          }
        )
      }
    }
  }

  private fun homeStatCell(item: HomeStatItem): LinearLayout {
    return LinearLayout(this).apply {
      orientation = LinearLayout.VERTICAL
      gravity = Gravity.CENTER_VERTICAL
      setPadding(dp(18), dp(10), dp(14), dp(10))
      setBackgroundResource(R.drawable.atelier_home_stat_card)
      addView(TextView(this@MainActivity).apply {
        text = item.value.toString()
        textSize = 27f
        setTypeface(typeface, Typeface.BOLD)
        setTextColor(ContextCompat.getColor(this@MainActivity, item.colorRes))
      })
      addView(TextView(this@MainActivity).apply {
        text = item.label
        textSize = 12f
        setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_text))
        alpha = 0.78f
      })
    }
  }
  private fun addCard(parent: LinearLayout = nativeContent): LinearLayout {
    val card = LinearLayout(this).apply {
      orientation = LinearLayout.VERTICAL
      setPadding(dp(16), dp(14), dp(16), dp(14))
      setBackgroundResource(R.drawable.atelier_card_background)
    }
    parent.addView(
      card,
      LinearLayout.LayoutParams(
        ViewGroup.LayoutParams.MATCH_PARENT,
        ViewGroup.LayoutParams.WRAP_CONTENT
      ).apply {
        topMargin = dp(8)
        bottomMargin = dp(4)
      }
    )
    return card
  }

  private fun addText(
    text: String,
    parent: LinearLayout = nativeContent,
    textSize: Float = 14f,
    bold: Boolean = false
  ): TextView {
    val view = TextView(this).apply {
      this.text = text
      this.textSize = textSize
      setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_text))
      if (bold) {
        setTypeface(typeface, Typeface.BOLD)
      }
      setLineSpacing(0f, 1.08f)
      setPadding(0, dp(3), 0, dp(3))
    }
    parent.addView(
      view,
      LinearLayout.LayoutParams(
        ViewGroup.LayoutParams.MATCH_PARENT,
        ViewGroup.LayoutParams.WRAP_CONTENT
      )
    )
    return view
  }

  private fun addSection(title: String, parent: LinearLayout = nativeContent) {
    addText(title, parent, 21f, true).apply {
      setPadding(0, dp(20), 0, dp(8))
      setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_blue))
    }
  }

  private fun addInput(
    label: String,
    value: String = "",
    parent: LinearLayout = nativeContent,
    lines: Int = 1,
    password: Boolean = false
  ): EditText {
    addText(label, parent, 13f, true)
    val input = EditText(this).apply {
      setText(value)
      setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_text))
      setHintTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_muted))
      setBackgroundResource(R.drawable.control_background)
      setPadding(dp(12), 0, dp(12), 0)
      minHeight = dp(if (lines > 1) 86 else 48)
      if (password) {
        inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
      } else {
        inputType = InputType.TYPE_CLASS_TEXT
      }
      if (lines > 1) {
        minLines = lines
        gravity = Gravity.TOP or Gravity.START
        setSingleLine(false)
      } else {
        setSingleLine(true)
      }
    }
    parent.addView(
      input,
      LinearLayout.LayoutParams(
        ViewGroup.LayoutParams.MATCH_PARENT,
        ViewGroup.LayoutParams.WRAP_CONTENT
      ).apply {
        topMargin = dp(4)
        bottomMargin = dp(8)
      }
    )
    return input
  }

  private fun addSpinner(
    label: String,
    values: List<String>,
    selectedValue: String = "",
    parent: LinearLayout = nativeContent
  ): Spinner {
    addText(label, parent, 13f, true)
    val spinner = Spinner(this).apply {
      adapter = createSpinnerAdapter(values.ifEmpty { listOf("") })
      setBackgroundResource(R.drawable.control_background)
      setPadding(dp(10), 0, dp(10), 0)
    }
    val index = values.indexOf(selectedValue)
    if (index >= 0) {
      spinner.setSelection(index)
    }
    parent.addView(
      spinner,
      LinearLayout.LayoutParams(
        ViewGroup.LayoutParams.MATCH_PARENT,
        dp(48)
      ).apply {
        topMargin = dp(4)
        bottomMargin = dp(8)
      }
    )
    return spinner
  }

  private fun addCheckBox(
    label: String,
    checked: Boolean = false,
    parent: LinearLayout = nativeContent
  ): CheckBox {
    val checkBox = CheckBox(this).apply {
      text = label
      isChecked = checked
      setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_text))
      buttonTintList = ColorStateList.valueOf(ContextCompat.getColor(this@MainActivity, R.color.apsys_taupe))
      setPadding(0, dp(6), 0, dp(6))
    }
    parent.addView(
      checkBox,
      LinearLayout.LayoutParams(
        ViewGroup.LayoutParams.MATCH_PARENT,
        ViewGroup.LayoutParams.WRAP_CONTENT
      ).apply {
        topMargin = dp(6)
        bottomMargin = dp(6)
      }
    )
    return checkBox
  }

  private fun addActionCard(
    tag: String,
    title: String,
    subtitle: String,
    parent: LinearLayout = nativeContent,
    primary: Boolean = false,
    onClick: () -> Unit
  ): LinearLayout {
    val card = LinearLayout(this).apply {
      orientation = LinearLayout.HORIZONTAL
      gravity = Gravity.CENTER_VERTICAL
      isClickable = true
      isFocusable = true
      minimumHeight = dp(if (primary) 88 else 84)
      setPadding(dp(16), dp(16), dp(16), dp(16))
      setBackgroundResource(if (primary) R.drawable.atelier_scan_cta_background else R.drawable.atelier_card_background)
      setOnClickListener { onClick() }
    }
    val badge = TextView(this).apply {
      text = tag
      gravity = Gravity.CENTER
      textSize = if (primary) 15f else 14f
      setTypeface(typeface, Typeface.BOLD)
      setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_blue))
      setBackgroundResource(if (primary) R.drawable.atelier_soft_panel else R.drawable.control_background)
    }
    card.addView(
      badge,
      LinearLayout.LayoutParams(dp(58), dp(58)).apply { rightMargin = dp(14) }
    )
    val texts = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
    addText(title, texts, if (primary) 19f else 18f, true).apply {
      setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_blue))
    }
    addText(subtitle, texts, 14f, false).apply {
      setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_muted))
    }
    card.addView(texts, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
    parent.addView(
      card,
      LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
        topMargin = dp(if (primary) 14 else 10)
        bottomMargin = dp(4)
      }
    )
    return card
  }

  private fun addButton(
    label: String,
    parent: LinearLayout = nativeContent,
    primary: Boolean = false,
    onClick: () -> Unit
  ): MaterialButton {
    val button = MaterialButton(this).apply {
      text = label
      isAllCaps = false
      textSize = 14f
      letterSpacing = 0f
      minHeight = dp(52)
      minimumHeight = dp(52)
      cornerRadius = dp(7)
      setPadding(dp(12), dp(7), dp(12), dp(7))
      maxLines = 2
      setTextColor(ContextCompat.getColor(this@MainActivity, if (primary) android.R.color.white else R.color.apsys_blue))
      backgroundTintList = ColorStateList.valueOf(ContextCompat.getColor(this@MainActivity, if (primary) R.color.apsys_blue else android.R.color.white))
      strokeWidth = if (primary) 0 else dp(1)
      strokeColor = ColorStateList.valueOf(ContextCompat.getColor(this@MainActivity, R.color.apsys_taupe))
      setOnClickListener { onClick() }
    }
    parent.addView(
      button,
      LinearLayout.LayoutParams(
        ViewGroup.LayoutParams.MATCH_PARENT,
        ViewGroup.LayoutParams.WRAP_CONTENT
      ).apply {
        topMargin = dp(8)
        bottomMargin = dp(4)
      }
    )
    return button
  }

  private fun addStatStrip(items: List<Pair<String, Int>>) {
    val container = LinearLayout(this).apply {
      orientation = LinearLayout.VERTICAL
      setPadding(dp(12), dp(12), dp(12), dp(12))
      setBackgroundResource(R.drawable.atelier_soft_panel)
    }
    nativeContent.addView(
      container,
      LinearLayout.LayoutParams(
        ViewGroup.LayoutParams.MATCH_PARENT,
        ViewGroup.LayoutParams.WRAP_CONTENT
      ).apply {
        topMargin = dp(8)
        bottomMargin = dp(8)
      }
    )

    items.chunked(2).forEachIndexed { rowIndex, rowItems ->
      val row = LinearLayout(this).apply {
        orientation = LinearLayout.HORIZONTAL
      }
      container.addView(
        row,
        LinearLayout.LayoutParams(
          ViewGroup.LayoutParams.MATCH_PARENT,
          ViewGroup.LayoutParams.WRAP_CONTENT
        ).apply {
          if (rowIndex > 0) topMargin = dp(10)
        }
      )
      rowItems.forEachIndexed { index, item ->
        row.addView(
          statCell(item.first, item.second),
          LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply {
            if (index > 0) leftMargin = dp(10)
          }
        )
      }
      if (rowItems.size == 1) {
        row.addView(View(this), LinearLayout.LayoutParams(0, 1, 1f).apply { leftMargin = dp(10) })
      }
    }
  }

  private fun statCell(label: String, value: Int): LinearLayout {
    return LinearLayout(this).apply {
      orientation = LinearLayout.VERTICAL
      minimumHeight = dp(82)
      setPadding(dp(12), dp(10), dp(12), dp(10))
      setBackgroundResource(R.drawable.atelier_card_background)
      addView(TextView(this@MainActivity).apply {
        text = value.toString()
        textSize = 31f
        setTypeface(typeface, Typeface.BOLD)
        setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_blue))
      })
      addView(TextView(this@MainActivity).apply {
        text = label
        textSize = 14f
        setTextColor(ContextCompat.getColor(this@MainActivity, R.color.apsys_muted))
      })
    }
  }

  private fun confirmAction(title: String, message: String, onConfirm: () -> Unit) {
    AlertDialog.Builder(this)
      .setTitle(title)
      .setMessage(message)
      .setNegativeButton("Annuler", null)
      .setPositiveButton("Confirmer") { _, _ -> onConfirm() }
      .show()
  }

  private fun stat(stats: Map<String, Int>?, key: String): Int {
    return stats?.get(key) ?: 0
  }

  private fun showDashboardScreen(serial: String = "") {
    loadNativeScreen(
      "Tableau de bord",
      { showDashboardScreen(serial) },
      MobileDashboardResponse::class.java,
      { it.dashboard(serial) }
    ) { response ->
      updateCsrf(response.csrfToken)
      activeClientOptions = cleanOptions(response.systemFieldOptions?.get("client"))
      response.message?.takeIf { it.isNotBlank() }?.let { addText(it, textSize = 15f, bold = true) }

      addSection("Vue rapide")
      addStatStrip(
        listOf(
          "Actifs" to stat(response.stats, "actifs"),
          "Non affectes" to stat(response.stats, "non_affecte"),
          "Stock" to stat(response.stats, "stock"),
          "SAV" to stat(response.stats, "sav"),
          "Corbeille" to stat(response.stats, "corbeille"),
          "QC OK" to stat(response.qualityStats, "ok"),
          "QC a traiter" to stat(response.qualityStats, "a_traiter")
        )
      )

      val alerts = response.qualityAlerts.orEmpty()
      if (alerts.isNotEmpty()) {
        addSection("Controle qualite a traiter")
        alerts.forEach { product ->
        val card = addCard()
        val productLabel = listOf(product.productFamily.orEmpty(), product.produit.orEmpty())
          .filter { it.isNotBlank() }
          .joinToString(" / ")
        addText("${product.serial.orEmpty()} - $productLabel", card, 14f, true)
          val quality = response.qualityBySerial?.get(product.serial.orEmpty())
          val label = response.qualityLabels?.get(quality?.resultat) ?: "A controler"
          addText(label, card, 13f)
          addButton("Ouvrir le controle", card) { showQualityScreen(product.serial.orEmpty()) }
        }
      }

      addSection("Rechercher / enregistrer")
      val searchInput = addInput("Numero de serie", response.serialRecherche.orEmpty())
      addButton("Rechercher", primary = true) {
        showDashboardScreen(searchInput.text?.toString().orEmpty())
      }

      renderProductEditor(response, response.product, response.serialRecherche.orEmpty())
    }
  }

  private fun renderProductEditor(
    response: MobileDashboardResponse,
    product: ProductDto?,
    fallbackSerial: String
  ) {
    val isAdmin = response.isAdmin
    val serialValue = product?.serial ?: fallbackSerial
    if (fallbackSerial.isNotBlank() && product == null) {
      addText("Aucun produit actif trouve pour ce numero. Tu peux le creer ci-dessous.", textSize = 13f, bold = true)
    }

    val serialInput = addInput("Numero de serie", serialValue)
    val categories = productCategoryOptions(response)
    val families = productFamilyOptions(response, categories)
    val familyChoices = listOf("") + families.map { it.name }
    val productFamilySpinner = addSpinner("Produit", familyChoices, product?.productFamily.orEmpty())
    val productChoices = listOf("") + categories.map { it.nom } + if (isAdmin) listOf("Creer un nouveau sous-ensemble") else emptyList()
    val productSpinner = addSpinner("Sous-ensemble", productChoices, product?.produit.orEmpty())
    bindProductCategorySpinners(
      productFamilySpinner,
      productSpinner,
      families,
      categories,
      product?.produit.orEmpty(),
      if (isAdmin) listOf("Creer un nouveau sous-ensemble") else emptyList()
    )
    val newProductInput = if (isAdmin) {
      addInput("Nouveau sous-ensemble", "")
    } else {
      null
    }
    val statusSpinner = addSpinner("Statut", response.statuses.orEmpty(), product?.statut.orEmpty())
    val clientInput = if (isAdmin) addInput("Client", product?.client.orEmpty()) else null
    val dateFabInput = if (isAdmin) addInput("Date fabrication", product?.dateFab.orEmpty()) else null
    val ordreFabricationInput = if (isAdmin) addInput("Ordre fabrication", product?.ordreFabrication.orEmpty()) else null
    val commentInput = addInput("Commentaire", product?.commentaire.orEmpty(), lines = 3)
    val customEditors = mutableListOf<CustomFieldEditor>()
    response.customFields.orEmpty().forEach { field ->
      val fieldId = field.id
      val currentValue = response.customValues?.get(fieldId.toString()).orEmpty()
      val label = field.label.orEmpty().ifBlank { "Champ $fieldId" }
      if (field.fieldType == "select" && !field.options.isNullOrEmpty()) {
        val options = listOf("") + field.options.orEmpty()
        customEditors.add(CustomFieldEditor(fieldId, spinner = addSpinner(label, options, currentValue)))
      } else {
        customEditors.add(CustomFieldEditor(fieldId, input = addInput(label, currentValue)))
      }
    }

    addButton("Enregistrer", primary = true) {
      val selectedProduct = selected(productSpinner)
      val apiProduct = if (selectedProduct == "Creer un nouveau sous-ensemble") {
        "Creer un nouvel article"
      } else {
        selectedProduct
      }
      saveProductFromEditor(
        serialInput.text?.toString().orEmpty(),
        apiProduct,
        newProductInput?.text?.toString().orEmpty(),
        selected(statusSpinner),
        clientInput?.text?.toString().orEmpty(),
        dateFabInput?.text?.toString().orEmpty(),
        ordreFabricationInput?.text?.toString().orEmpty(),
        commentInput.text?.toString().orEmpty(),
        families.firstOrNull { it.name == selected(productFamilySpinner) }?.id,
        categoryIdForName(categories, selectedProduct),
        customEditors.associate { editor ->
          editor.fieldId.toString() to (
            editor.spinner?.let { selected(it) }
              ?: editor.input?.text?.toString().orEmpty()
          )
        }
      )
    }

    if (product != null) {
      addButton("Historique produit") { showHistoryScreen(product.serial.orEmpty()) }
      addButton("Controle qualite") { showQualityScreen(product.serial.orEmpty()) }
      val logs = response.productLogs.orEmpty()
      if (logs.isNotEmpty()) {
        addSection("Derniers logs")
        logs.forEach { log ->
          addText("${log.createdAt.orEmpty()} - ${log.action.orEmpty()} - ${log.username ?: "system"}")
        }
      }
    }
  }

  private fun saveProductFromEditor(
    serial: String,
    product: String,
    newProduct: String,
    status: String,
    client: String,
    dateFab: String,
    ordreFabrication: String,
    comment: String,
    productFamilyId: Int? = null,
    sousEnsembleId: Int? = null,
    customFields: Map<String, String> = emptyMap()
  ) {
    lifecycleScope.launch {
      val result = runCatching {
        withContext(Dispatchers.IO) {
          readJson(
            api().saveProduct(
              SaveProductRequest(
                csrfToken = activeCsrfToken,
                serial = serial,
                produit = product,
                produitSelect = product,
                produitNew = newProduct,
                productFamilyId = productFamilyId,
                sousEnsembleId = sousEnsembleId,
                statut = status,
                emplacement = if (status == finishedManufacturingStatus) stockLocation else "",
                client = client,
                dateFab = dateFab,
                ordreFabrication = ordreFabrication,
                commentaire = comment,
                customFields = customFields
              )
            ),
            MobileDashboardResponse::class.java
          )
        }
      }
      result
        .onSuccess {
          updateCsrf(it.csrfToken)
          nativeContent.removeAllViews()
          it.message?.let { message -> addText(message, textSize = 15f, bold = true) }
          renderProductEditor(it, it.product, serial)
        }
        .onFailure { addText(it.localizedMessage ?: "Enregistrement impossible", textSize = 15f, bold = true) }
    }
  }

  private fun showManufacturingScreen(batchSerials: List<String> = emptyList()) {
    val cleanBatch = batchSerials
      .map { it.trim().uppercase(Locale.ROOT) }
      .filter { it.isNotBlank() }
      .distinct()
    val batchQuery = cleanBatch.joinToString(",")
    loadNativeScreen(
      if (cleanBatch.isEmpty()) "Fin fabrication" else "Fin fabrication lot",
      { showManufacturingScreen(cleanBatch) },
      MobileManufacturingResponse::class.java,
      { it.manufacturing(batchQuery) }
    ) { response ->
      renderManufacturingScreen(response, cleanBatch)
    }
  }

  private fun renderManufacturingScreen(
    response: MobileManufacturingResponse,
    batchSerials: List<String>
  ) {
    updateCsrf(response.csrfToken)
    response.message?.takeIf { it.isNotBlank() }?.let { addText(it, textSize = 15f, bold = true) }
    response.errors.orEmpty().forEach { addText(it, textSize = 13f, bold = true) }

    val pendingProducts = response.pendingProducts.orEmpty()
    val readyStockProducts = response.readyStockProducts.orEmpty()
    addStatStrip(
      listOf(
        "Fiches a remplir" to pendingProducts.size,
        "Prets stock" to readyStockProducts.size
      )
    )

    if (pendingProducts.isNotEmpty()) {
      addSection("Fiches fin fabrication")
      val batchDateInput = addInput("Date fabrication pour le lot", todayForProduct())
      val batchOrderInput = addInput("Ordre fabrication pour le lot")
      val batchCustomEditors = response.productionFields.orEmpty().map { field ->
        addCustomFieldEditor(field, "", nativeContent, "Lot - ")
      }
      val editors = mutableListOf<ManufacturingFinishEditor>()
      val defaultChecked = batchSerials.isNotEmpty() || pendingProducts.size == 1
      pendingProducts.forEach { product ->
        val card = addCard()
        val serial = product.serial.orEmpty()
        val productLabel = listOf(product.productFamily.orEmpty(), product.produit.orEmpty())
          .filter { it.isNotBlank() }
          .joinToString(" / ")
        addText(serial, card, 15f, true)
        addText(productLabel.ifBlank { "Produit non renseigne" }, card, 13f)
        addText("Statut : ${product.statut.orEmpty()}", card, 13f)
        val selectedInput = addCheckBox("Selectionner pour validation", defaultChecked, card)
        val dateInput = addInput("Date fabrication", product.dateFab.orEmpty().ifBlank { todayForProduct() }, card)
        val orderInput = addInput("Ordre fabrication", product.ordreFabrication.orEmpty(), card)
        val values = response.customValues?.get(serial).orEmpty()
        val customEditors = customFieldsForItem(
          response.productionFields,
          response.specificProductionFieldsBySerial?.get(serial)
        ).map { field ->
          addCustomFieldEditor(field, values[field.id.toString()].orEmpty(), card)
        }
        editors.add(
          ManufacturingFinishEditor(
            serial = serial,
            selectedInput = selectedInput,
            dateInput = dateInput,
            orderInput = orderInput,
            customEditors = customEditors
          )
        )
      }
      addButton("Valider les fiches selectionnees", primary = true) {
        saveManufacturingFinish(editors, batchDateInput, batchOrderInput, batchCustomEditors, batchSerials)
      }
    } else {
      addText("Aucune fiche fin fabrication a remplir.", textSize = 14f, bold = true)
    }

    if (readyStockProducts.isNotEmpty()) {
      addSection("Entree en stock")
      val batchLogistiqueEditors = response.logistiqueFields.orEmpty().map { field ->
        addCustomFieldEditor(field, "", nativeContent, "Lot - ")
      }
      val stockEditors = mutableListOf<ManufacturingStockEditor>()
      val defaultChecked = batchSerials.isNotEmpty() || readyStockProducts.size == 1
      readyStockProducts.forEach { product ->
        val card = addCard()
        val serial = product.serial.orEmpty()
        val productLabel = listOf(product.productFamily.orEmpty(), product.produit.orEmpty())
          .filter { it.isNotBlank() }
          .joinToString(" / ")
        addText(serial, card, 15f, true)
        addText(productLabel.ifBlank { "Produit non renseigne" }, card, 13f)
        addText("Date : ${product.dateFab.orEmpty()}  |  OF : ${product.ordreFabrication.orEmpty()}", card, 13f)
        val selectedInput = addCheckBox("Selectionner pour entree stock", defaultChecked, card)
        val values = response.customValues?.get(serial).orEmpty()
        val customEditors = customFieldsForItem(
          response.logistiqueFields,
          response.specificLogistiqueFieldsBySerial?.get(serial)
        ).map { field ->
          addCustomFieldEditor(field, values[field.id.toString()].orEmpty(), card)
        }
        stockEditors.add(
          ManufacturingStockEditor(
            serial = serial,
            selectedInput = selectedInput,
            customEditors = customEditors
          )
        )
      }
      addButton("Mettre en stock les selectionnes", primary = true) {
        saveManufacturingStock(stockEditors, batchLogistiqueEditors, batchSerials)
      }
    } else {
      addText("Aucun produit pret a entrer en stock.", textSize = 14f, bold = true)
    }
  }

  private fun saveManufacturingFinish(
    editors: List<ManufacturingFinishEditor>,
    batchDateInput: EditText,
    batchOrderInput: EditText,
    batchCustomEditors: List<CustomFieldEditor>,
    batchSerials: List<String>
  ) {
    val batchDate = batchDateInput.text?.toString().orEmpty().trim()
    val batchOrder = batchOrderInput.text?.toString().orEmpty().trim()
    val selectedEditors = editors.filter { it.selectedInput.isChecked }
    if (selectedEditors.isEmpty()) {
      addText("Selectionne au moins un produit.", textSize = 15f, bold = true)
      return
    }

    val items = selectedEditors.map { editor ->
      ManufacturingSaveItem(
        serial = editor.serial,
        dateFab = batchDate.ifBlank { editor.dateInput.text?.toString().orEmpty().trim() },
        ordreFabrication = batchOrder.ifBlank { editor.orderInput.text?.toString().orEmpty().trim() },
        customFields = mergedCustomValues(batchCustomEditors, editor.customEditors)
      )
    }
    val invalid = items.filter { it.dateFab.isBlank() || it.ordreFabrication.isBlank() }
    if (invalid.isNotEmpty()) {
      addText(
        "Date fabrication et ordre fabrication obligatoires pour : ${invalid.joinToString(", ") { it.serial }}",
        textSize = 15f,
        bold = true
      )
      return
    }

    lifecycleScope.launch {
      val result = runCatching {
        withContext(Dispatchers.IO) {
          readJson(
            api().saveManufacturing(ManufacturingSaveRequest(activeCsrfToken, items)),
            MobileManufacturingResponse::class.java
          )
        }
      }
      nativeContent.removeAllViews()
      result
        .onSuccess { renderManufacturingScreen(it, batchSerials) }
        .onFailure { addText(it.localizedMessage ?: "Validation fin fabrication impossible", textSize = 15f, bold = true) }
    }
  }

  private fun saveManufacturingStock(
    editors: List<ManufacturingStockEditor>,
    batchCustomEditors: List<CustomFieldEditor>,
    batchSerials: List<String>
  ) {
    val selectedEditors = editors.filter { it.selectedInput.isChecked }
    if (selectedEditors.isEmpty()) {
      addText("Selectionne au moins un produit a mettre en stock.", textSize = 15f, bold = true)
      return
    }

    val items = selectedEditors.map { editor ->
      ManufacturingStockItem(
        serial = editor.serial,
        customFields = mergedCustomValues(batchCustomEditors, editor.customEditors)
      )
    }

    lifecycleScope.launch {
      val result = runCatching {
        withContext(Dispatchers.IO) {
          readJson(
            api().stockManufacturing(ManufacturingStockRequest(activeCsrfToken, items)),
            MobileManufacturingResponse::class.java
          )
        }
      }
      nativeContent.removeAllViews()
      result
        .onSuccess { renderManufacturingScreen(it, batchSerials) }
        .onFailure { addText(it.localizedMessage ?: "Entree en stock impossible", textSize = 15f, bold = true) }
    }
  }

  private fun customFieldsForItem(
    commonFields: List<CustomFieldDto>?,
    specificFields: List<CustomFieldDto>?
  ): List<CustomFieldDto> {
    val seen = mutableSetOf<Int>()
    return (commonFields.orEmpty() + specificFields.orEmpty()).filter { field ->
      seen.add(field.id)
    }
  }
  private fun addCustomFieldEditor(
    field: CustomFieldDto,
    currentValue: String,
    parent: LinearLayout,
    labelPrefix: String = ""
  ): CustomFieldEditor {
    val label = "$labelPrefix${field.label.orEmpty().ifBlank { "Champ ${field.id}" }}"
    return if (field.fieldType == "select" && !field.options.isNullOrEmpty()) {
      val options = (listOf("") + field.options.orEmpty() + listOf(currentValue))
        .filter { it.isNotBlank() }
        .distinct()
      CustomFieldEditor(field.id, spinner = addSpinner(label, listOf("") + options, currentValue, parent))
    } else {
      CustomFieldEditor(field.id, input = addInput(label, currentValue, parent))
    }
  }

  private fun customEditorValue(editor: CustomFieldEditor): String {
    return editor.spinner?.let { selected(it) }
      ?: editor.input?.text?.toString().orEmpty()
  }

  private fun mergedCustomValues(
    batchEditors: List<CustomFieldEditor>,
    rowEditors: List<CustomFieldEditor>
  ): Map<String, String> {
    val batchValues = batchEditors.associate { it.fieldId to customEditorValue(it).trim() }
    return rowEditors.associate { editor ->
      val batchValue = batchValues[editor.fieldId].orEmpty()
      editor.fieldId.toString() to batchValue.ifBlank { customEditorValue(editor).trim() }
    }
  }

  private fun showProductsScreen() {
    loadNativeScreen(
      "Produits",
      { showProductsScreen() },
      MobileProductsResponse::class.java,
      { it.products() }
    ) { response ->
      updateCsrf(response.csrfToken)
      response.message?.takeIf { it.isNotBlank() }?.let { addText(it, textSize = 15f, bold = true) }
      if (response.isAdmin) {
        addButton("Exporter les actifs XLS") { exportSerials(false, false) }
        addButton("Exporter les non affectes XLS") { exportSerials(false, true) }
      }
      addSection("Liste des produits")
      response.products.orEmpty().forEach { product ->
        val card = addCard()
        addText(product.serial.orEmpty(), card, 15f, true)
        val productLabel = listOf(product.productFamily.orEmpty(), product.produit.orEmpty())
          .filter { it.isNotBlank() }
          .joinToString(" / ")
        addText("$productLabel - ${product.statut.orEmpty()}", card)
        addText("Client: ${product.client.orEmpty()}  |  Date: ${product.dateFab.orEmpty()}  |  OF: ${product.ordreFabrication.orEmpty()}", card, 13f)
        addText("Derniere modif: ${product.updatedBy.orEmpty()} ${product.updatedAt.orEmpty()}", card, 12f)
        addButton("Modifier", card, primary = true) { showDashboardScreen(product.serial.orEmpty()) }
        addButton("Historique", card) { showHistoryScreen(product.serial.orEmpty()) }
        if (response.isAdmin) {
          addButton("Mettre en corbeille", card) {
            confirmAction("Corbeille", "Mettre ${product.serial} dans la corbeille ?") {
              trashProduct(product.serial.orEmpty())
            }
          }
        }
      }
    }
  }

  private fun trashProduct(serial: String) {
    lifecycleScope.launch {
      val result = runCatching {
        withContext(Dispatchers.IO) {
          readJson(api().trashProduct(ProductTrashRequest(activeCsrfToken, serial)), MobileProductsResponse::class.java)
        }
      }
      result
        .onSuccess {
          updateCsrf(it.csrfToken)
          showProductsScreen()
        }
        .onFailure { addText(it.localizedMessage ?: "Mise en corbeille impossible", textSize = 15f, bold = true) }
    }
  }

  private fun showHistoryScreen(serial: String) {
    loadNativeScreen(
      "Historique",
      { showHistoryScreen(serial) },
      MobileHistoryResponse::class.java,
      { it.productHistory(serial) }
    ) { response ->
      updateCsrf(response.csrfToken)
        val product = response.product
      if (product != null) {
        addSection(product.serial.orEmpty())
        val productLabel = listOf(product.productFamily.orEmpty(), product.produit.orEmpty())
          .filter { it.isNotBlank() }
          .joinToString(" / ")
        addText("$productLabel - ${product.statut.orEmpty()}")
        addText("Cree par: ${product.createdByUsername ?: "system"} le ${product.createdAt.orEmpty()}")
        addText("Modifie par: ${product.updatedByUsername ?: product.updatedBy ?: "system"} le ${product.updatedAt.orEmpty()}")
      }
      addSection("Logs")
      response.logs.orEmpty().forEach { log ->
        val card = addCard()
        addText("${log.createdAt.orEmpty()} - ${log.action.orEmpty()}", card, 14f, true)
        addText("${log.username ?: "system"} - ${log.role.orEmpty()}", card, 13f)
        if (!log.ancienneValeur.isNullOrBlank()) addText("Avant: ${log.ancienneValeur}", card, 12f)
        if (!log.nouvelleValeur.isNullOrBlank()) addText("Apres: ${log.nouvelleValeur}", card, 12f)
      }
    }
  }

  private fun showQualityScreen(serial: String = "", batchSerials: List<String> = emptyList()) {
    val cleanBatch = batchSerials
      .map { it.trim().uppercase(Locale.ROOT) }
      .filter { it.isNotBlank() }
      .distinct()
    val batchQuery = cleanBatch.joinToString(",")
    loadNativeScreen(
      if (cleanBatch.isEmpty()) "Controle qualite" else "Controle qualite lot",
      { showQualityScreen(serial, cleanBatch) },
      MobileQualityResponse::class.java,
      { it.quality(serial, batchQuery) }
    ) { response ->
      updateCsrf(response.csrfToken)
      response.message?.takeIf { it.isNotBlank() }?.let { addText(it, textSize = 15f, bold = true) }
      response.errors.orEmpty().forEach { addText(it, textSize = 13f, bold = true) }
      val editors = mutableListOf<QualityEditor>()
      val options = qualityOptions(response.qualityLabels)
      response.products.orEmpty().forEach { product ->
        val card = addCard()
        val productLabel = listOf(product.productFamily.orEmpty(), product.produit.orEmpty())
          .filter { it.isNotBlank() }
          .joinToString(" / ")
        addText("${product.serial.orEmpty()} - $productLabel", card, 15f, true)
        addText("Statut : ${product.statut.orEmpty()}", card, 13f)
        val quality = response.qualityBySerial?.get(product.serial.orEmpty())
        val plan = response.qualityPlanBySerial?.get(product.serial.orEmpty())
        val currentStep = plan?.currentStep ?: quality?.currentStep ?: 1
        val currentStepName = plan?.currentStepName.orEmpty().ifBlank { "Etape $currentStep" }
        addText(
          "$currentStepName - ${(plan?.completedSteps ?: quality?.completedSteps ?: 0)} / ${(plan?.totalSteps ?: quality?.totalSteps ?: 1)} etape(s) validee(s)",
          card,
          13f,
          true
        )
        val rules = plan?.currentRules
          .orEmpty()
          .ifEmpty {
            response.qualityRulesByProduct
              ?.get(product.produit.orEmpty())
              .orEmpty()
              .filter { (it.stepOrder ?: 1) == currentStep }
          }
          .ifEmpty { defaultQualityRules(product.produit.orEmpty(), currentStep, currentStepName) }
        val savedByLabel = quality?.checks.orEmpty().associateBy { it.label }
        val checkEditors = rules.mapIndexed { index, rule ->
          val label = rule.label.orEmpty().ifBlank { "Controle ${index + 1}" }
          val displayLabel = if (rule.isBlocking) "$label (bloquant)" else "$label (non bloquant)"
          val saved = savedByLabel[label]?.value ?: "en_attente"
          QualityCheckEditor(
            rule = rule,
            spinner = addSpinner(displayLabel, options.map { it.second }, qualityLabel(options, saved), card)
          )
        }
        val commentInput = addInput("Commentaire qualite", quality?.commentaire.orEmpty(), card, lines = 2)
        val moveToStockInput = addCheckBox(
          "Fiche fin fabrication requise avant stock",
          checked = false,
          parent = card
        )
        moveToStockInput.isEnabled = false
        editors.add(
          QualityEditor(
            serial = product.serial.orEmpty(),
            checkEditors = checkEditors,
            commentInput = commentInput,
            moveToStockInput = moveToStockInput,
            options = options,
            qualityStep = currentStep
          )
        )
      }
      if (editors.isEmpty()) {
        addText("Aucun controle qualite en attente.", textSize = 15f, bold = true)
      } else {
        addButton("Enregistrer le controle qualite", primary = true) {
          saveQuality(editors, cleanBatch)
        }
      }
    }
  }

  private fun qualityOptions(labels: Map<String, String>?): List<Pair<String, String>> {
    val source = labels ?: mapOf(
      "en_attente" to "A controler",
      "ok" to "Controle OK",
      "ko" to "Non conforme"
    )
    return listOf("en_attente", "ok", "ko").map { value -> value to (source[value] ?: value) }
  }

  private fun qualityLabel(options: List<Pair<String, String>>, value: String?): String {
    return options.firstOrNull { it.first == value }?.second ?: options.first().second
  }

  private fun qualityValue(options: List<Pair<String, String>>, label: String): String {
    return options.firstOrNull { it.second == label }?.first ?: options.first().first
  }

  private fun defaultQualityRules(productName: String, stepOrder: Int = 1, stepName: String = "Etape 1"): List<QualityRuleDto> {
    return listOf(
      QualityRuleDto(productName = productName, label = "Controle visuel", stepOrder = stepOrder, stepName = stepName, sortOrder = 1, isDefault = true),
      QualityRuleDto(productName = productName, label = "Controle fonctionnel", stepOrder = stepOrder, stepName = stepName, sortOrder = 2, isDefault = true),
      QualityRuleDto(productName = productName, label = "Controle etiquette", stepOrder = stepOrder, stepName = stepName, sortOrder = 3, isDefault = true)
    )
  }

  private fun saveQuality(editors: List<QualityEditor>, batchSerials: List<String> = emptyList()) {
    val items = editors.map {
      val checks = it.checkEditors.mapIndexed { index, editor ->
        QualityCheckValueDto(
          ruleId = editor.rule.id?.toString().orEmpty().ifBlank { "default_$index" },
          label = editor.rule.label.orEmpty(),
          stepOrder = editor.rule.stepOrder ?: it.qualityStep,
          stepName = editor.rule.stepName ?: "Etape ${it.qualityStep}",
          isBlocking = editor.rule.isBlocking,
          value = qualityValue(it.options, selected(editor.spinner))
        )
      }
      QualitySaveItem(
        serial = it.serial,
        resultat = "en_attente",
        controleVisuel = checks.getOrNull(0)?.value ?: "en_attente",
        controleFonctionnel = checks.getOrNull(1)?.value ?: "en_attente",
        controleEtiquette = checks.getOrNull(2)?.value ?: "en_attente",
        commentaire = it.commentInput.text?.toString().orEmpty(),
        checks = checks,
        qualityStep = it.qualityStep,
        moveToStock = it.moveToStockInput.isChecked
      )
    }
    lifecycleScope.launch {
      val result = runCatching {
        withContext(Dispatchers.IO) {
          val saved = readJson(
            api().saveQuality(QualitySaveRequest(activeCsrfToken, items)),
            MobileQualityResponse::class.java
          )
          updateCsrf(saved.csrfToken)
          if (batchSerials.isEmpty()) {
            saved
          } else {
            readJson(
              api().quality("", batchSerials.joinToString(",")),
              MobileQualityResponse::class.java
            )
          }
        }
      }
      result
        .onSuccess { response ->
          updateCsrf(response.csrfToken)
          if (batchSerials.isEmpty()) {
            showQualityScreen()
          } else {
            handleBatchQualitySaved(response, batchSerials)
          }
        }
        .onFailure { addText(it.localizedMessage ?: "Controle qualite impossible", textSize = 15f, bold = true) }
    }
  }

  private fun handleBatchQualitySaved(response: MobileQualityResponse, batchSerials: List<String>) {
    val serials = batchSerials
      .map { it.trim().uppercase(Locale.ROOT) }
      .filter { it.isNotBlank() }
      .distinct()
    val plans = response.qualityPlanBySerial.orEmpty()
    val relevantSerials = serials.filter { serial ->
      response.products.orEmpty().any { it.serial == serial }
    }
    val failed = relevantSerials.any { plans[it]?.hasFailed == true }
    val allOk = relevantSerials.isNotEmpty() && relevantSerials.all { plans[it]?.allOk == true }
    val canContinue = relevantSerials.any {
      val plan = plans[it]
      plan != null && !plan.allOk && !plan.hasFailed &&
        (plan.totalSteps ?: 1) > (plan.completedSteps ?: 0)
    }
    val hasMultipleSteps = relevantSerials.any { (plans[it]?.totalSteps ?: 1) > 1 }

    when {
      failed -> {
        batchStage = BatchStage.ASSIGNED
        renderScans()
        AlertDialog.Builder(this)
          .setTitle("Lot non conforme")
          .setMessage("Au moins un controle bloquant est KO. Les produits concernes passent en non conforme.")
          .setNegativeButton("Quitter") { _, _ -> showMenuScreen() }
          .setPositiveButton("Reprendre") { _, _ -> showQualityScreen(batchSerials = relevantSerials) }
          .show()
      }
      allOk -> {
        batchStage = BatchStage.ASSIGNED
        renderScans()
        AlertDialog.Builder(this)
          .setTitle("Controle qualite OK")
          .setMessage("Remplis la fiche fin de fabrication avant l'entree en stock.")
          .setNegativeButton("Quitter") { _, _ -> showMenuScreen() }
          .setPositiveButton("Fiche fin fabrication") { _, _ -> showManufacturingScreen(relevantSerials) }
          .show()
      }
      hasMultipleSteps && canContinue -> {
        AlertDialog.Builder(this)
          .setTitle("Etape enregistree")
          .setMessage("Une autre etape de controle est disponible pour ce lot.")
          .setNegativeButton("Quitter") { _, _ -> showMenuScreen() }
          .setPositiveButton("Controle suivant") { _, _ -> showQualityScreen(batchSerials = relevantSerials) }
          .show()
      }
      else -> {
        AlertDialog.Builder(this)
          .setTitle("Controle enregistre")
          .setMessage("Le lot reste en controle qualite.")
          .setNegativeButton("Quitter") { _, _ -> showMenuScreen() }
          .setPositiveButton("Reprendre") { _, _ -> showQualityScreen(batchSerials = relevantSerials) }
          .show()
      }
    }
  }

  private fun showBatchLocationDialog(serials: List<String>) {
    val statuses = activeStatuses.ifEmpty { fallbackStatuses }.filter { it.isNotBlank() }
    if (statuses.isEmpty()) {
      finishBatchLot("Controle OK. Aucun statut disponible.")
      return
    }
    var selectedIndex = statuses.indexOf(finishedManufacturingStatus).takeIf { it >= 0 } ?: 0
    AlertDialog.Builder(this)
      .setTitle("Situer les produits")
      .setMessage("Tous les controles sont OK. Choisis ou placer le lot.")
      .setSingleChoiceItems(statuses.toTypedArray(), selectedIndex) { _, which ->
        selectedIndex = which
      }
      .setNegativeButton("Quitter") { _, _ -> showMenuScreen() }
      .setPositiveButton("Valider") { _, _ ->
        assignBatchStatus(serials, statuses[selectedIndex])
      }
      .show()
  }

  private fun assignBatchStatus(serials: List<String>, status: String) {
    scanStatus.text = "Mise a jour du statut..."
    lifecycleScope.launch {
      val result = runCatching {
        withContext(Dispatchers.IO) {
          var csrf = activeCsrfToken
          var saved = 0
          serials.forEach { serial ->
            val dashboard = readJson(api().dashboard(serial), MobileDashboardResponse::class.java)
            val product = dashboard.product ?: throw IllegalStateException("$serial : produit introuvable")
            val response = readJson(
              api().saveProduct(
                SaveProductRequest(
                  csrfToken = csrf,
                  serial = serial,
                  produit = product.produit.orEmpty(),
                  produitSelect = product.produit.orEmpty(),
                  statut = status,
                  emplacement = if (status == finishedManufacturingStatus) stockLocation else product.emplacement.orEmpty(),
                  client = product.client.orEmpty(),
                  dateFab = product.dateFab.orEmpty(),
                  ordreFabrication = product.ordreFabrication.orEmpty(),
                  commentaire = product.commentaire.orEmpty()
                )
              ),
              MobileDashboardResponse::class.java
            )
            csrf = response.csrfToken ?: csrf
            saved += 1
          }
          csrf to saved
        }
      }
      result
        .onSuccess { (csrf, saved) ->
          updateCsrf(csrf)
          finishBatchLot("$saved produit(s) place(s) en $status.")
        }
        .onFailure {
          scanStatus.text = it.localizedMessage ?: "Mise a jour du statut impossible"
        }
    }
  }

  private fun finishBatchLot(message: String) {
    scans.clear()
    currentIndex = -1
    batchStage = BatchStage.SCANNING
    saveScans()
    renderScans()
    AlertDialog.Builder(this)
      .setTitle("Lot termine")
      .setMessage(message)
      .setPositiveButton("Quitter") { _, _ -> showMenuScreen() }
      .show()
  }

  private fun showSerialGenerateScreen(prefix: String = "", width: Int = 7) {
    loadNativeScreen(
      "Generation",
      { showSerialGenerateScreen(prefix, width) },
      MobileGenerateConfigResponse::class.java,
      { it.serialGenerateConfig(prefix, width) }
    ) { response ->
      updateCsrf(response.csrfToken)
      addText("Actifs: ${response.totalActifs}  |  Corbeille: ${response.totalCorbeille}")
      val lastSerial = response.nextSerialPreview?.takeIf { it.isNotBlank() } ?: "aucun"
      addText("Dernier numero genere: $lastSerial", textSize = 15f, bold = true)
      val prefixInput = addInput("Prefixe")
      val startInput = addInput("Numero de depart")
      val quantityInput = addInput("Quantite")
      addButton("Generer les numeros", primary = true) {
        generateSerials(
          prefixInput.text?.toString().orEmpty(),
          "",
          startInput.text?.toString().orEmpty(),
          quantityInput.text?.toString()?.toIntOrNull() ?: 0
        )
      }
      addButton("Exporter les actifs XLS") { exportSerials(false, false) }
      if (response.lastCount > 0) {
        addButton("Exporter la derniere generation XLS (${response.lastCount})") { exportLastGeneration() }
      }
    }
  }

  private fun generateSerials(prefix: String, separator: String, start: String, quantity: Int) {
    lifecycleScope.launch {
      val result = runCatching {
        withContext(Dispatchers.IO) {
          readJson(
            api().generateSerials(
              GenerateSerialsRequest(activeCsrfToken, prefix, separator, start, quantity)
            ),
            MobileGenerateResponse::class.java
          )
        }
      }
      nativeContent.removeAllViews()
      result
        .onSuccess { response ->
          updateCsrf(response.csrfToken)
          addText(response.message.orEmpty(), textSize = 15f, bold = true)
          response.errors.orEmpty().forEach { addText(it, textSize = 13f, bold = true) }
          response.result.orEmpty().take(80).forEach { row ->
            addText("${row.serial.orEmpty()} - ${row.url.orEmpty()}")
          }
          addButton("Retour generation") { showSerialGenerateScreen() }
          if (response.generationId != null) {
            addButton("Exporter cette generation XLS") { exportLastGeneration() }
          }
        }
        .onFailure { addText(it.localizedMessage ?: "Generation impossible", textSize = 15f, bold = true) }
    }
  }

  private fun showSerialManageScreen() {
    loadNativeScreen(
      "Corbeille",
      { showSerialManageScreen() },
      MobileManageResponse::class.java,
      { it.serialsManage() }
    ) { response ->
      updateCsrf(response.csrfToken)
      response.message?.takeIf { it.isNotBlank() }?.let { addText(it, textSize = 15f, bold = true) }
      addText("Actifs: ${response.totalActifs}  |  Corbeille: ${response.totalCorbeille}")
      addButton("Exporter corbeille XLS") { exportSerials(true, false) }

      addSection("Mettre en corbeille")
      val serialInput = addInput("Numero precis")
      addButton("Mettre ce numero en corbeille") {
        confirmAction("Corbeille", "Deplacer ce numero dans la corbeille ?") {
          postSerialAction(SerialActionRequest(activeCsrfToken, "delete_serial", serial = serialInput.text?.toString().orEmpty()))
        }
      }
      val prefixInput = addInput("Prefixe")
      addButton("Mettre un prefixe en corbeille") {
        confirmAction("Corbeille", "Deplacer tous les produits avec ce prefixe ?") {
          postSerialAction(SerialActionRequest(activeCsrfToken, "delete_prefixe", deletePrefixe = prefixInput.text?.toString().orEmpty()))
        }
      }
      val categorySpinner = addSpinner("Categorie", response.categories.orEmpty())
      addButton("Mettre une categorie en corbeille") {
        confirmAction("Corbeille", "Deplacer cette categorie dans la corbeille ?") {
          postSerialAction(SerialActionRequest(activeCsrfToken, "delete_categorie", deleteCategorie = selected(categorySpinner)))
        }
      }
      val rangePrefix = addInput("Prefixe plage")
      val rangeStart = addInput("Debut plage")
      val rangeEnd = addInput("Fin plage")
      addButton("Mettre une plage en corbeille") {
        confirmAction("Corbeille", "Deplacer cette plage dans la corbeille ?") {
          postSerialAction(
            SerialActionRequest(
              activeCsrfToken,
              "delete_plage",
              plagePrefixe = rangePrefix.text?.toString().orEmpty(),
              plageDebut = rangeStart.text?.toString().orEmpty(),
              plageFin = rangeEnd.text?.toString().orEmpty()
            )
          )
        }
      }

      addSection("Corbeille")
      addButton("Restaurer toute la corbeille", primary = true) {
        confirmAction("Restaurer", "Restaurer toute la corbeille ?") {
          postSerialAction(SerialActionRequest(activeCsrfToken, "restore_all"))
        }
      }
      addButton("Vider definitivement", primary = true) {
        confirmAction("Suppression definitive", "Supprimer definitivement toute la corbeille ?") {
          postSerialAction(SerialActionRequest(activeCsrfToken, "empty_trash"))
        }
      }
      response.trashRows.orEmpty().forEach { row ->
        val card = addCard()
        addText(row.serial.orEmpty(), card, 15f, true)
        addText("${row.produit.orEmpty()} - ${row.statut.orEmpty()}", card)
        addText("Supprime le: ${row.deletedAt.orEmpty()}", card, 12f)
        addButton("Restaurer", card) {
          postSerialAction(SerialActionRequest(activeCsrfToken, "restore_serial", serial = row.serial.orEmpty()))
        }
      }
    }
  }

  private fun postSerialAction(request: SerialActionRequest) {
    lifecycleScope.launch {
      val result = runCatching {
        withContext(Dispatchers.IO) {
          readJson(api().serialsAction(request), MobileManageResponse::class.java)
        }
      }
      result
        .onSuccess {
          updateCsrf(it.csrfToken)
          showSerialManageScreen()
        }
        .onFailure { addText(it.localizedMessage ?: "Action corbeille impossible", textSize = 15f, bold = true) }
    }
  }

  private fun showUsersScreen() {
    loadNativeScreen(
      "Utilisateurs",
      { showUsersScreen() },
      MobileUsersResponse::class.java,
      { it.users() }
    ) { response ->
      updateCsrf(response.csrfToken)
      response.message?.takeIf { it.isNotBlank() }?.let { addText(it, textSize = 15f, bold = true) }
      val usernameInput = addInput("Nom utilisateur")
      val passwordInput = addInput("Mot de passe", password = true)
      val roleSpinner = addSpinner("Role", listOf("admin", "operateur", "superadmin"), "operateur")
      addButton("Creer / mettre a jour", primary = true) {
        saveUser(
          usernameInput.text?.toString().orEmpty(),
          passwordInput.text?.toString().orEmpty(),
          selected(roleSpinner)
        )
      }
      addSection("Utilisateurs")
      response.users.orEmpty().forEach { user ->
        addText("${user.username} - ${user.role}")
      }
    }
  }

  private fun saveUser(username: String, password: String, role: String) {
    lifecycleScope.launch {
      val result = runCatching {
        withContext(Dispatchers.IO) {
          readJson(api().saveUser(UserSaveRequest(activeCsrfToken, username, password, role)), MobileUsersResponse::class.java)
        }
      }
      result
        .onSuccess { showUsersScreen() }
        .onFailure { addText(it.localizedMessage ?: "Utilisateur impossible", textSize = 15f, bold = true) }
    }
  }

  private fun showPasswordScreen() {
    showNativeLoading("Mot de passe") { showPasswordScreen() }
    nativeContent.removeAllViews()
    val currentInput = addInput("Mot de passe actuel", password = true)
    val newInput = addInput("Nouveau mot de passe", password = true)
    val confirmInput = addInput("Confirmer le nouveau mot de passe", password = true)
    addButton("Mettre a jour", primary = true) {
      updatePassword(
        currentInput.text?.toString().orEmpty(),
        newInput.text?.toString().orEmpty(),
        confirmInput.text?.toString().orEmpty()
      )
    }
  }

  private fun updatePassword(current: String, next: String, confirm: String) {
    lifecycleScope.launch {
      val result = runCatching {
        withContext(Dispatchers.IO) {
          readJson(
            api().updatePassword(PasswordUpdateRequest(activeCsrfToken, current, next, confirm)),
            MessageResponse::class.java
          )
        }
      }
      result
        .onSuccess {
          updateCsrf(it.csrfToken)
          addText(it.message.orEmpty(), textSize = 15f, bold = true)
        }
        .onFailure { addText(it.localizedMessage ?: "Mot de passe impossible", textSize = 15f, bold = true) }
    }
  }

  private fun exportSerials(trash: Boolean, unassigned: Boolean) {
    lifecycleScope.launch {
      val result = runCatching {
        withContext(Dispatchers.IO) {
          readJson(
            api().exportSerials(
              trash = if (trash) "1" else "0",
              unassigned = if (unassigned) "1" else "0"
            ),
            CsvExportResponse::class.java
          )
        }
      }
      result
        .onSuccess { shareExcelText(it.filename, it.xls ?: it.csv.orEmpty()) }
        .onFailure { addText(it.localizedMessage ?: "Export Excel impossible", textSize = 15f, bold = true) }
    }
  }

  private fun exportLastGeneration() {
    lifecycleScope.launch {
      val result = runCatching {
        withContext(Dispatchers.IO) {
          readJson(api().exportLastGeneration(), CsvExportResponse::class.java)
        }
      }
      result
        .onSuccess { shareExcelText(it.filename, it.xls ?: it.csv.orEmpty()) }
        .onFailure { addText(it.localizedMessage ?: "Export generation impossible", textSize = 15f, bold = true) }
    }
  }

  private fun shareExcelText(filename: String, xlsText: String) {
    val exportDir = File(getExternalFilesDir("exports") ?: filesDir, "xls")
    exportDir.mkdirs()
    val safeName = filename.ifBlank { "apsys_qr_export_${fileTimestamp()}.xls" }
    val file = File(exportDir, safeName)
    file.writeText(xlsText, Charsets.UTF_8)
    val uri = FileProvider.getUriForFile(this, "$packageName.fileprovider", file)
    val intent = Intent(Intent.ACTION_SEND).apply {
      type = "application/vnd.ms-excel"
      putExtra(Intent.EXTRA_STREAM, uri)
      putExtra(Intent.EXTRA_SUBJECT, file.name)
      addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    }
    startActivity(Intent.createChooser(intent, "Envoyer le fichier Excel"))
  }

  private fun readSiteResponse(response: Response<ResponseBody>): String {
    val raw = if (response.isSuccessful) {
      response.body()?.string().orEmpty()
    } else {
      response.errorBody()?.string().orEmpty()
    }

    if (!response.isSuccessful) {
      throw IllegalStateException(siteErrorMessage(response.code(), response.message(), raw))
    }

    if (raw.isBlank()) {
      throw IllegalStateException("Reponse site vide")
    }

    return raw
  }

  private fun siteErrorMessage(code: Int, status: String, raw: String): String {
    val siteMessage = parseSiteError(raw)
    return if (siteMessage.isBlank()) {
      "Site HTTP $code $status"
    } else {
      "Site HTTP $code : $siteMessage"
    }
  }

  private fun parseSiteError(raw: String): String {
    val cleaned = raw.trim()
    if (cleaned.isBlank()) return ""

    val parsed = runCatching {
      gson.fromJson(cleaned, ApiErrorResponse::class.java)
    }.getOrNull()

    return listOf(parsed?.error, parsed?.detail)
      .firstOrNull { !it.isNullOrBlank() }
      ?: cleaned.take(180)
  }

  private fun <T> parseJson(raw: String, type: Class<T>): T {
    return try {
      gson.fromJson(raw, type)
    } catch (error: JsonSyntaxException) {
      throw IllegalStateException("Reponse site invalide : ${raw.take(120)}", error)
    }
  }

  private fun confirmClear() {
    if (scans.isEmpty()) {
      scanStatus.text = "Liste deja vide"
      return
    }

    AlertDialog.Builder(this)
      .setTitle("Vider la liste ?")
      .setMessage("Les scans hors ligne seront supprimes de ce telephone.")
      .setNegativeButton("Annuler", null)
      .setPositiveButton("Vider") { _, _ ->
        scans.clear()
        resetBatchProgress()
        currentIndex = -1
        saveScans()
        renderScans()
        scanStatus.text = "Liste videe"
      }
      .show()
  }

  private fun setSpinnerItems(spinner: Spinner, values: List<String>) {
    spinner.adapter = createSpinnerAdapter(values)
  }

  private fun createSpinnerAdapter(values: List<String>): ArrayAdapter<String> {
    return ArrayAdapter(this, R.layout.spinner_item, values).also {
      it.setDropDownViewResource(R.layout.spinner_dropdown_item)
    }
  }

  private fun selected(spinner: Spinner): String {
    return spinner.selectedItem?.toString().orEmpty()
  }

  private fun cleanOptions(values: List<String>?): List<String> {
    return values.orEmpty()
      .map { it.trim() }
      .filter { it.isNotBlank() }
      .distinct()
  }

  private fun categoryIdForName(categories: List<ProductCategoryDto>, productName: String): Int? {
    return categories.firstOrNull { it.nom == productName }?.id?.takeIf { it > 0 }
  }

  private fun setSpinnerSelection(spinner: Spinner, value: String) {
    val index = (0 until spinner.count).firstOrNull {
      spinner.getItemAtPosition(it).toString() == value
    }
    if (index != null) spinner.setSelection(index)
  }

  private fun productCategoryOptions(response: MobileDashboardResponse): List<ProductCategoryDto> {
    val categories = response.productCategories.orEmpty()
      .filter { it.nom.isNotBlank() && !it.nom.contains("non affect", ignoreCase = true) }
    if (categories.isNotEmpty()) return categories
    return (response.operatorCategories ?: response.categories.orEmpty())
      .filter { it.isNotBlank() && !it.contains("non affect", ignoreCase = true) }
      .ifEmpty { fallbackProducts.filter { !it.contains("non affect", ignoreCase = true) } }
      .map { name -> ProductCategoryDto(0, name) }
  }

  private fun productFamilyOptions(
    response: MobileDashboardResponse,
    categories: List<ProductCategoryDto>
  ): List<ProductFamilyDto> {
    val families = response.productFamilies.orEmpty()
    if (families.isNotEmpty()) return families
    return categories
      .mapNotNull { category ->
        val familyId = category.familyId ?: return@mapNotNull null
        ProductFamilyDto(familyId, category.familyName.orEmpty().ifBlank { "Classe $familyId" })
      }
      .distinctBy { it.id }
  }

  private fun bindProductCategorySpinners(
    familySpinner: Spinner,
    productSpinner: Spinner,
    families: List<ProductFamilyDto>,
    categories: List<ProductCategoryDto>,
    selectedProduct: String,
    extraOptions: List<String> = emptyList()
  ) {
    fun refreshProducts() {
      val familyName = selected(familySpinner)
      val familyId = families.firstOrNull { it.name == familyName }?.id
      val values = categories
        .filter { familyId == null || it.familyId == familyId }
        .map { it.nom }
      setSpinnerItems(productSpinner, listOf("") + values + extraOptions)
      setSpinnerSelection(productSpinner, selectedProduct)
    }
    refreshProducts()
    familySpinner.onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
      override fun onItemSelected(parent: AdapterView<*>?, view: View?, position: Int, id: Long) {
        refreshProducts()
      }

      override fun onNothingSelected(parent: AdapterView<*>?) {
        refreshProducts()
      }
    }
  }

  private fun loadScans() {
    val json = prefs.getString("scans", null) ?: return
    val type = object : TypeToken<List<OfflineScan>>() {}.type
    val restored = runCatching {
      gson.fromJson<List<OfflineScan>>(json, type)
    }.getOrNull().orEmpty()
    scans.clear()
    scans.addAll(restored.distinctBy { it.serial })
    currentIndex = scans.lastIndex
  }

  private fun saveScans() {
    prefs.edit().putString("scans", gson.toJson(scans)).apply()
  }

  private fun timestampForCsv(): String {
    return SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.FRANCE).format(Date())
  }

  private fun todayForProduct(): String {
    return SimpleDateFormat("yyyy-MM-dd", Locale.FRANCE).format(Date())
  }

  private fun fileTimestamp(): String {
    return SimpleDateFormat("yyyyMMdd_HHmmss", Locale.FRANCE).format(Date())
  }

  private fun dp(value: Int): Int {
    return (value * resources.displayMetrics.density).toInt()
  }

}

data class ScanSerialResolution(
  val serial: String,
  val csrfToken: String? = null
)

data class HomeStatItem(
  val label: String,
  val value: Int,
  val colorRes: Int
)

data class OfflineScan(
  val serial: String,
  val produit: String,
  val statut: String,
  val client: String,
  val dateFab: String,
  val commentaire: String,
  val scannedAt: String
)

enum class BatchStage {
  SCANNING,
  VERIFIED,
  ASSIGNED
}

enum class ScannerMode {
  PRODUCTION_BATCH,
  LOGISTICS
}

data class QualityEditor(
  val serial: String,
  val checkEditors: List<QualityCheckEditor>,
  val commentInput: EditText,
  val moveToStockInput: CheckBox,
  val options: List<Pair<String, String>>,
  val qualityStep: Int
)

data class QualityCheckEditor(
  val rule: QualityRuleDto,
  val spinner: Spinner
)

data class ProductAssignmentEditor(
  val familySpinner: Spinner,
  val productSpinner: Spinner
)

data class ManufacturingFinishEditor(
  val serial: String,
  val selectedInput: CheckBox,
  val dateInput: EditText,
  val orderInput: EditText,
  val customEditors: List<CustomFieldEditor>
)

data class ManufacturingStockEditor(
  val serial: String,
  val selectedInput: CheckBox,
  val customEditors: List<CustomFieldEditor>
)

data class SystemFieldEditor(
  val key: String,
  val input: EditText? = null,
  val spinner: Spinner? = null
)

data class CustomFieldEditor(
  val fieldId: Int,
  val input: EditText? = null,
  val spinner: Spinner? = null
)
