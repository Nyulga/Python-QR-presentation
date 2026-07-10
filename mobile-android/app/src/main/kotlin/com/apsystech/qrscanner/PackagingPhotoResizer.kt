package com.apsystech.qrscanner

import android.content.ContentResolver
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import java.io.ByteArrayOutputStream

/**
 * Réduit une photo d'emballage (mission #9) avant l'upload : décodage sous-échantillonné,
 * mise à l'échelle au côté max recommandé, recompression JPEG.
 *
 * Rôle : appliquer concrètement, avec l'API graphique Android, les décisions de taille
 * calculées (sans Android) par [PackagingPhotoScaling]. Sépare la glue Bitmap de la logique
 * pure pour garder cette dernière testable en JVM.
 * Couche : présentation (front mobile).
 *
 * Robustesse : renvoie `null` si l'image n'a pas pu être décodée (format exotique, corrompue).
 * L'appelant peut alors se rabattre sur l'envoi des octets d'origine.
 */
object PackagingPhotoResizer {

    /**
     * Lit l'image pointée par [uri] et renvoie une version JPEG réduite (≤ 1600 px de côté,
     * qualité 80), ou `null` si le décodage échoue.
     */
    fun resizeToJpeg(resolver: ContentResolver, uri: Uri): ByteArray? {
        val (srcWidth, srcHeight) = readBounds(resolver, uri) ?: return null
        val sampleSize = PackagingPhotoScaling.computeInSampleSize(srcWidth, srcHeight)
        val decoded = decodeSampled(resolver, uri, sampleSize) ?: return null
        return try {
            val (targetWidth, targetHeight) =
                PackagingPhotoScaling.computeTargetDimensions(decoded.width, decoded.height)
            val scaled = if (targetWidth == decoded.width && targetHeight == decoded.height) {
                decoded
            } else {
                Bitmap.createScaledBitmap(decoded, targetWidth, targetHeight, true)
            }
            val output = ByteArrayOutputStream()
            scaled.compress(Bitmap.CompressFormat.JPEG, PackagingPhotoScaling.JPEG_QUALITY, output)
            if (scaled !== decoded) scaled.recycle()
            output.toByteArray()
        } finally {
            decoded.recycle()
        }
    }

    /** Lit uniquement les dimensions (largeur, hauteur) sans charger les pixels en mémoire. */
    private fun readBounds(resolver: ContentResolver, uri: Uri): Pair<Int, Int>? {
        val options = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        resolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, options) }
        if (options.outWidth <= 0 || options.outHeight <= 0) return null
        return options.outWidth to options.outHeight
    }

    /** Décode réellement l'image avec le facteur de sous-échantillonnage [sampleSize]. */
    private fun decodeSampled(resolver: ContentResolver, uri: Uri, sampleSize: Int): Bitmap? {
        val options = BitmapFactory.Options().apply { inSampleSize = sampleSize }
        return resolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, options) }
    }
}
