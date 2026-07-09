package com.apsystech.qrscanner

import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * Filet JVM (mission #9) : verrouille les calculs de mise à l'échelle des photos d'emballage.
 * Objectif : garantir qu'on ne dépasse pas le côté max recommandé (1600 px) et qu'on ne
 * gonfle jamais une image déjà petite, indépendamment de toute dépendance Android.
 */
class PackagingPhotoScalingTest {

    @Test
    fun computeInSampleSize_stays_one_when_image_is_small() {
        assertEquals(1, PackagingPhotoScaling.computeInSampleSize(1200, 900, 1600))
    }

    @Test
    fun computeInSampleSize_grows_by_power_of_two_for_large_images() {
        // 4000 px de large : 4000/2 = 2000 >= 1600 → on peut sous-échantillonner d'un cran.
        assertEquals(2, PackagingPhotoScaling.computeInSampleSize(4000, 3000, 1600))
        // 8000 px : 8000/4 = 2000 >= 1600 → deux crans.
        assertEquals(4, PackagingPhotoScaling.computeInSampleSize(8000, 6000, 1600))
    }

    @Test
    fun computeInSampleSize_is_safe_on_degenerate_dimensions() {
        assertEquals(1, PackagingPhotoScaling.computeInSampleSize(0, 0, 1600))
    }

    @Test
    fun computeTargetDimensions_keeps_small_images_unchanged() {
        assertEquals(1200 to 900, PackagingPhotoScaling.computeTargetDimensions(1200, 900, 1600))
    }

    @Test
    fun computeTargetDimensions_scales_down_preserving_ratio() {
        // 4000×3000 (ratio 4:3) → plus grand côté ramené à 1600.
        assertEquals(1600 to 1200, PackagingPhotoScaling.computeTargetDimensions(4000, 3000, 1600))
    }

    @Test
    fun computeTargetDimensions_handles_portrait_orientation() {
        assertEquals(1200 to 1600, PackagingPhotoScaling.computeTargetDimensions(3000, 4000, 1600))
    }
}
