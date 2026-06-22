package com.apsystech.qrscanner

import androidx.camera.core.ExperimentalGetImage
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageProxy
import com.google.mlkit.vision.barcode.BarcodeScanner
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.common.InputImage

class QrAnalyzer(
  private val scanner: BarcodeScanner,
  private val onQrCode: (String) -> Unit
) : ImageAnalysis.Analyzer {
  @Volatile
  private var isProcessing = false

  @ExperimentalGetImage
  override fun analyze(imageProxy: ImageProxy) {
    val mediaImage = imageProxy.image

    if (mediaImage == null || isProcessing) {
      imageProxy.close()
      return
    }

    isProcessing = true
    val image = InputImage.fromMediaImage(mediaImage, imageProxy.imageInfo.rotationDegrees)

    scanner.process(image)
      .addOnSuccessListener { barcodes ->
        val qr = barcodes
          .firstOrNull { it.format == Barcode.FORMAT_QR_CODE && !it.rawValue.isNullOrBlank() }
          ?.rawValue

        if (!qr.isNullOrBlank()) {
          onQrCode(qr)
        }
      }
      .addOnCompleteListener {
        isProcessing = false
        imageProxy.close()
      }
  }
}
