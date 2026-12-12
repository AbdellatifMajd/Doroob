<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Support\Facades\DB;

/*
 * Contour d'un lieu (chemin ou relation OpenStreetMap fermés) : le service VPR sait ainsi
 * qu'une photo de référence a été prise dans le site, pas seulement près de son centre.
 * Ajout seul : aucune ligne n'est modifiée. Rempli par python pipeline.py places.
 */
return new class extends Migration
{
    public function up(): void
    {
        DB::statement('ALTER TABLE places ADD COLUMN IF NOT EXISTS area geography(MultiPolygon, 4326)');
        DB::statement('CREATE INDEX IF NOT EXISTS places_area_gist ON places USING GIST (area)');
    }

    public function down(): void
    {
        DB::statement('DROP INDEX IF EXISTS places_area_gist');
        DB::statement('ALTER TABLE places DROP COLUMN IF EXISTS area');
    }
};
