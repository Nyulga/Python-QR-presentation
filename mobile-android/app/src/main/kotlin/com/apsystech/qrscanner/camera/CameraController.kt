package com.apsystech.qrscanner.camera

import android.content.Context
import androidx.camera.core.Camera
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.Preview
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.core.content.ContextCompat
import androidx.lifecycle.LifecycleOwner
import com.apsystech.qrscanner.QrAnalyzer
import com.apsystech.qrscanner.storage.MobilePreferences
import com.google.mlkit.vision.barcode.BarcodeScanning
import com.google.mlkit.vision.barcode.BarcodeScannerOptions
import com.google.mlkit.vision.barcode.common.Barcode
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

/**
 * Pilote la caméra (CameraX) et la lecture de QR (ML Kit) : liaison à l'aperçu, analyse d'images,
 * zoom par pincement (persisté), démarrage/arrêt et libération des ressources.
 *
 * Rôle : sortir de `MainActivity` toute l'infrastructure caméra/scanner, à comportement strictement
 * identique. L'`Activity` conserve ce qui lui revient : la vue `PreviewView` (liée par
 * `findViewById`), le lanceur de permission caméra, le libellé de statut et le pipeline de scan
 * (`onRawQr` = résolution du numéro de série + machine à états du lot).
 * Couche : infrastructure (front mobile).
 *
 * Dépendances : [context] (fournisseur caméra, exécuteur principal) et [mobilePreferences]
 * (persistance du zoom). Le scanner ML Kit et l'exécuteur d'analyse sont créés dès la construction,
 * exactement comme l'ancien `onCreate` ; [shutdown] les libère depuis `onDestroy`.
 */
class CameraController(
    private val context: Context,
    private val mobilePreferences: MobilePreferences,
) {
    private val scanner = BarcodeScanning.getClient(
        BarcodeScannerOptions.Builder()
            .setBarcodeFormats(Barcode.FORMAT_QR_CODE)
            .build()
    )
    private val cameraExecutor: ExecutorService = Executors.newSingleThreadExecutor()
    private var camera: Camera? = null
    private var cameraProvider: ProcessCameraProvider? = null
    private var scannerZoomRatio: Float = mobilePreferences.scannerZoomRatio()

    /**
     * Démarre l'aperçu + l'analyse liés à [lifecycleOwner], restaure le zoom mémorisé, puis
     * appelle [onReady] (mise à jour du statut). Chaque QR lu est remonté à [onRawQr] sur le
     * thread principal.
     */
    fun start(
        lifecycleOwner: LifecycleOwner,
        previewView: PreviewView,
        onRawQr: (String) -> Unit,
        onReady: () -> Unit,
    ) {
        val cameraProviderFuture = ProcessCameraProvider.getInstance(context)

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
                        ContextCompat.getMainExecutor(context).execute { onRawQr(rawValue) }
                    })
                }

            provider.unbindAll()
            camera = provider.bindToLifecycle(
                lifecycleOwner,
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
            onReady()
        }, ContextCompat.getMainExecutor(context))
    }

    /** Détache la caméra (aperçu + analyse) sans libérer scanner/exécuteur. */
    fun stop() {
        cameraProvider?.unbindAll()
        camera = null
    }

    /** Applique un facteur d'échelle de pincement au zoom courant (borné). Retourne true si traité. */
    fun onScale(scaleFactor: Float): Boolean {
        val zoomState = camera?.cameraInfo?.zoomState?.value ?: return false
        val nextZoom = (zoomState.zoomRatio * scaleFactor)
            .coerceIn(zoomState.minZoomRatio, zoomState.maxZoomRatio)
        camera?.cameraControl?.setZoomRatio(nextZoom)
        scannerZoomRatio = nextZoom
        return true
    }

    /** Persiste le zoom courant en fin de geste de pincement. */
    fun onScaleEnd() {
        mobilePreferences.saveScannerZoomRatio(scannerZoomRatio)
    }

    /** Libère caméra, scanner et exécuteur (à appeler depuis `onDestroy`). */
    fun shutdown() {
        cameraProvider?.unbindAll()
        scanner.close()
        cameraExecutor.shutdown()
    }
}
