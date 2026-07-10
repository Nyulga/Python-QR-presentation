package com.apsystech.qrscanner

/**
 * Calculs de mise à l'échelle des photos d'emballage (mission #9), extraits sans dépendance
 * Android pour rester testables en JVM pure (cf. filet de tests M21).
 *
 * Rôle : décider de combien réduire une image avant l'upload, afin de respecter la
 * recommandation du contrat (≤ 1600 px de côté) et d'alléger le réseau. La décompression
 * Bitmap elle-même vit dans [PackagingPhotoResizer].
 * Couche : présentation (front mobile), logique pure.
 */
object PackagingPhotoScaling {

    /** Côté maximal recommandé par le contrat mobile (#9) pour une photo d'emballage. */
    const val MAX_DIMENSION = 1600

    /** Qualité JPEG appliquée à la recompression (compromis poids / lisibilité). */
    const val JPEG_QUALITY = 80

    /**
     * Facteur de sous-échantillonnage (puissance de 2) à passer à `BitmapFactory` pour décoder
     * une image de [srcWidth]×[srcHeight] sans dépasser inutilement [maxDimension] au décodage.
     * Renvoie au minimum 1.
     */
    fun computeInSampleSize(srcWidth: Int, srcHeight: Int, maxDimension: Int = MAX_DIMENSION): Int {
        if (srcWidth <= 0 || srcHeight <= 0 || maxDimension <= 0) return 1
        var sampleSize = 1
        val largest = maxOf(srcWidth, srcHeight)
        while (largest / (sampleSize * 2) >= maxDimension) {
            sampleSize *= 2
        }
        return sampleSize
    }

    /**
     * Dimensions cibles (largeur, hauteur) après réduction pour que le plus grand côté n'excède
     * pas [maxDimension], en préservant le ratio. Ne jamais agrandir une image déjà plus petite.
     */
    fun computeTargetDimensions(
        width: Int,
        height: Int,
        maxDimension: Int = MAX_DIMENSION,
    ): Pair<Int, Int> {
        if (width <= 0 || height <= 0) return width to height
        val largest = maxOf(width, height)
        if (largest <= maxDimension) return width to height
        val ratio = maxDimension.toDouble() / largest.toDouble()
        val targetWidth = maxOf(1, Math.round(width * ratio).toInt())
        val targetHeight = maxOf(1, Math.round(height * ratio).toInt())
        return targetWidth to targetHeight
    }
}
