<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Schema;

/*
 * Association photo de référence <-> lieu du catalogue (plusieurs à plusieurs : une photo peut
 * montrer plusieurs lieux). Chaque association garde sa méthode, sa confiance, ses preuves et
 * son statut de validation : rien n'est modifié dans reference_images.
 */
return new class extends Migration
{
    public function up(): void
    {
        Schema::create('reference_place_links', function (Blueprint $table) {
            $table->id();

            $table->foreignId('reference_image_id')
                ->constrained('reference_images')
                ->cascadeOnDelete();
            $table->foreignId('place_id')
                ->constrained('places')
                ->cascadeOnDelete();

            // title_match (titre de la photo), manual (validation humaine)...
            $table->string('method', 30);
            $table->string('confidence', 10);
            // Score propre à la méthode (ex. ressemblance du nom reconnu dans le titre)
            $table->double('score')->nullable();
            // auto : créée par un script ; validated / rejected : décision humaine
            $table->string('status', 15)->default('auto');
            // Preuves : titre, nom reconnu, distance au lieu...
            $table->jsonb('evidence')->nullable();

            $table->timestampTz('created_at')->useCurrent();
            $table->timestampTz('updated_at')->useCurrent();

            $table->unique(['reference_image_id', 'place_id', 'method']);
            $table->index('place_id');
        });

        DB::statement("
            ALTER TABLE reference_place_links
            ADD CONSTRAINT reference_place_links_confidence_check
            CHECK (confidence IN ('HIGH', 'MEDIUM', 'LOW'))
        ");

        DB::statement("
            ALTER TABLE reference_place_links
            ADD CONSTRAINT reference_place_links_status_check
            CHECK (status IN ('auto', 'validated', 'rejected'))
        ");
    }

    public function down(): void
    {
        Schema::dropIfExists('reference_place_links');
    }
};
