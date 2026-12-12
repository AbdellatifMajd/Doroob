<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Schema;

/*
 * Catalogue des lieux touristiques (service VPR) : identité et coordonnées vérifiées d'un lieu.
 * Rempli par microservices/vpr-service/pipeline.py places (OpenStreetMap). Le lieu que montre
 * une photo de référence se calcule à chaque reconnaissance (contour : colonne area, ajoutée
 * par 2026_12_08_100000) ; aucune association n'est stockée.
 */
return new class extends Migration
{
    public function up(): void
    {
        DB::statement('CREATE EXTENSION IF NOT EXISTS postgis');

        Schema::create('places', function (Blueprint $table) {
            $table->id();

            $table->string('name');
            // Noms par langue ({"fr": "Mosquée Koutoubia", "en": "Koutoubia Mosque"})
            $table->jsonb('names')->default('{}');
            // Autres noms connus (ancien nom, nom court...), utilisés pour l'association
            $table->jsonb('alt_names')->default('[]');
            $table->string('category', 40);

            $table->double('latitude');
            $table->double('longitude');

            // Provenance : source, identifiant d'origine, licence et tags bruts
            $table->string('source', 30);
            $table->string('external_id');
            $table->string('wikidata_id', 20)->nullable();
            $table->string('license', 40)->nullable();
            $table->jsonb('source_tags')->nullable();
            $table->timestampTz('imported_at')->nullable();

            $table->timestampTz('created_at')->useCurrent();
            $table->timestampTz('updated_at')->useCurrent();

            // Un lieu d'une source n'est importé qu'une fois (réimport = mise à jour)
            $table->unique(['source', 'external_id']);
            $table->index('category');
        });

        DB::statement('
            ALTER TABLE places
            ADD CONSTRAINT places_coordinates_check
            CHECK (latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180)
        ');

        // Même principe que reference_images : position PostGIS calculée, jamais saisie
        DB::statement('
            ALTER TABLE places
            ADD COLUMN location geography(Point, 4326)
            GENERATED ALWAYS AS (
                ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)::geography
            ) STORED
        ');

        DB::statement('CREATE INDEX places_location_gist ON places USING GIST (location)');
    }

    public function down(): void
    {
        Schema::dropIfExists('places');
    }
};
