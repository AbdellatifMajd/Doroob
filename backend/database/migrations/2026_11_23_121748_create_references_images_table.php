
<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;
use Illuminate\Support\Facades\DB;

return new class extends Migration
{
    public function up(): void
    {
        DB::statement('CREATE EXTENSION IF NOT EXISTS postgis');
        Schema::create('reference_images', function (Blueprint $table) {
        $table->id();

        $table->string('source', 30);

        // Identifiant original Mapillary, pour éviter les doublons.
        $table->string('external_id');

        $table->double('latitude');
        $table->double('longitude');
        $table->text('image_url')->nullable();
        $table->text('storage_key')->nullable();
        $table->timestampTz('captured_at')->nullable();
        $table->double('compass_angle')->nullable();
        $table->string('embedding_status', 20)->default('pending');

        $table->timestampTz('created_at')->useCurrent();
        $table->timestampTz('updated_at')->useCurrent();

        // Une même photo ne peut pas être enregistrée deux fois.
        $table->unique(['source', 'external_id']);
    });


        // Garantit que les coordonnées GPS restent valides.
        DB::statement('
            ALTER TABLE reference_images
            ADD CONSTRAINT reference_images_coordinates_check
            CHECK (
                latitude BETWEEN -90 AND 90
                AND longitude BETWEEN -180 AND 180
            )
        ');

       // Génère automatiquement la position GPS à partir de la latitude et de la longitude.
        DB::statement('
            ALTER TABLE reference_images
            ADD COLUMN location geography(Point, 4326)
            GENERATED ALWAYS AS (
                ST_SetSRID(
                    ST_MakePoint(longitude, latitude),
                    4326
                )::geography
            ) STORED
        ');

        // Accélère la recherche des photos situées dans une zone géographique donnée.
        // Exemple : retrouver les photos à moins de 200 mètres d'un touriste.
        DB::statement('
            CREATE INDEX reference_images_location_gist
            ON reference_images USING GIST (location)
        ');

    }

    public function down(): void
    {
        Schema::dropIfExists('reference_images');
    }
};
