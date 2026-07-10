package com.apsystech.qrscanner.ui

/**
 * Construit l'écran « Photos d'emballage » (mission #9) proposé après la création d'un bon
 * de livraison : rappel du BL, compteur de photos, boutons de capture / galerie et bouton
 * « Terminer ».
 *
 * Rôle : sortir de `MainActivity` le rendu, purement UI, de cet écran. La capture, le
 * redimensionnement et l'upload restent dans l'`Activity` (ils touchent au `contentResolver`,
 * aux `ActivityResultLauncher` et à l'état de session).
 * Couche : présentation (front mobile).
 *
 * Dépendances :
 * - [host] : primitives UI partagées (voir [NativeUiHost]) ;
 * - [onTakePhoto] / [onPickFromGallery] / [onDone] : actions déclenchées par les boutons.
 *
 * Effets de bord : uniquement l'ajout de vues.
 */
class PackagingPhotosRenderer(private val host: NativeUiHost) {

    private val root get() = host.uiContentRoot

    /**
     * Rendu complet de l'écran (le conteneur est supposé déjà vidé en amont).
     *
     * @param deliveryNote numéro du bon de livraison (ex. `BL000123`).
     * @param count nombre de photos déjà attachées au BL.
     * @param status message d'état optionnel (confirmation d'ajout ou erreur serveur).
     * @param busy true pendant un upload : désactive les boutons de capture.
     */
    fun render(
        deliveryNote: String,
        count: Int,
        status: String?,
        busy: Boolean,
        onTakePhoto: () -> Unit,
        onPickFromGallery: () -> Unit,
        onDone: () -> Unit,
    ) {
        host.uiSection("Photos d'emballage", root)
        val card = host.uiCard(root)
        host.uiText("Bon de livraison $deliveryNote", card, 16f, true)
        host.uiText(
            "Photographie le colis avant expédition. Les photos restent internes (jamais publiées).",
            card,
            13f,
            false,
        )
        host.uiText(
            if (count > 0) "$count photo(s) déjà attachée(s)." else "Aucune photo pour l'instant.",
            card,
            14f,
            true,
        )
        status?.takeIf { it.isNotBlank() }?.let { host.uiText(it, card, 13f, true) }

        if (busy) {
            host.uiText("Envoi en cours…", card, 13f, false)
        } else {
            host.uiButton("Appareil photo", card, true) { onTakePhoto() }
            host.uiButton("Galerie", card, false) { onPickFromGallery() }
        }
        host.uiButton("Terminer", root, false) { onDone() }
    }
}
