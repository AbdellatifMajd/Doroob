<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Support\Facades\Schema;

/*
 * Le lieu que montre une photo de référence n'est plus stocké : le service VPR le calcule à
 * chaque reconnaissance, à partir de reference_images et places (titre, géotag, cap, contour).
 * Avant migrate, sauvegarder la table (README du service VPR, « Migration du catalogue ») :
 * down() la recrée vide, avec sa structure d'origine, pour y recharger cette sauvegarde.
 */
return new class extends Migration
{
    public function up(): void
    {
        Schema::dropIfExists('reference_place_links');
    }

    public function down(): void
    {
        (require __DIR__.'/2026_12_05_100100_create_reference_place_links_table.php')->up();
    }
};
