import polars as pl
import os

# Configuration des chemins d'accès
RAW_PATH = "/app/data/raw/"
PROCESSED_PATH = "/app/data/processed/"
INPUT_FILE = "atp_tennis.csv"

# Configuration de la période d'analyse
START_YEAR = 2015
END_YEAR = 2025

def clean_matches():
    print("[INFO] Demarrage du script de nettoyage des données ATP...")
    
    file_path = os.path.join(RAW_PATH, INPUT_FILE)
    
    if not os.path.exists(file_path):
        print(f"[ERREUR] Le fichier source est introuvable : {file_path}")
        return

    try:
        # 1. Chargement des données brutes
        df = pl.read_csv(file_path, ignore_errors=True, infer_schema_length=0)
        
        # 2. Conversion de la date et filtrage temporel
        df = df.with_columns(
            pl.col("Date").str.to_date(strict=False).dt.year().alias("year")
        )

        df = df.filter(
            (pl.col("year") >= START_YEAR) & 
            (pl.col("year") <= END_YEAR)
        )

        # 3. Application de la logique Vainqueur / Perdant
        df = df.with_columns([
            pl.when(pl.col("Winner") == pl.col("Player_1"))
            .then(pl.col("Player_2"))
            .otherwise(pl.col("Player_1"))
            .alias("loser_name"),

            pl.when(pl.col("Winner") == pl.col("Player_1"))
            .then(pl.col("Rank_1"))
            .otherwise(pl.col("Rank_2"))
            .cast(pl.Int32, strict=False)
            .alias("winner_rank"),

            pl.when(pl.col("Winner") == pl.col("Player_1"))
            .then(pl.col("Rank_2"))
            .otherwise(pl.col("Rank_1"))
            .cast(pl.Int32, strict=False)
            .alias("loser_rank")
        ])

        # 4. Standardisation des noms de colonnes
        df = df.rename({
            "Tournament": "tournament",
            "Surface": "surface",
            "Date": "match_date",
            "Round": "round",
            "Score": "score",
            "Winner": "winner_name",
            "Best of": "best_of",
            "Series": "series",
            "Court": "court"
        })

        # 5. Nettoyage des colonnes obsolètes
        cols_to_drop = ["Player_1", "Player_2", "Rank_1", "Rank_2"]
        existing_drop = [c for c in cols_to_drop if c in df.columns]
        df_final = df.drop(existing_drop)

        # 6. Réorganisation visuelle des colonnes
        # Définition de l'ordre prioritaire pour la lisibilité
        priority_order = [
            "tourney_name", 
            "tourney_date", 
            "year", 
            "series", 
            "court", 
            "surface", 
            "round", 
            "winner_name",
             "loser_name", 
            "winner_rank", 
            "loser_rank", 
            "score", 
            "best_of"
        ]
        
        # Récupération des autres colonnes (Points, Cotes, etc.) pour les mettre à la fin
        remaining_cols = [c for c in df_final.columns if c not in priority_order]
        
        # Construction de la liste finale ordonnée
        final_column_order = priority_order + remaining_cols
        
        # Application de l'ordre (en ne sélectionnant que les colonnes qui existent vraiment)
        existing_final_cols = [c for c in final_column_order if c in df_final.columns]
        df_final = df_final.select(existing_final_cols)

        # 7. Export des données
        os.makedirs(PROCESSED_PATH, exist_ok=True)
        output_path = os.path.join(PROCESSED_PATH, "matches_silver.parquet")
        df_final.write_parquet(output_path)

        print("[SUCCES] Traitement termine.")
        print(f"[INFO] Fichier genere : {output_path}")
        print(f"[INFO] Apercu de l'ordre des colonnes : {df_final.columns[:12]}")

    except Exception as e:
        print(f"[ERREUR] Exception : {e}")

if __name__ == "__main__":
    clean_matches()