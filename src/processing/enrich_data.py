import polars as pl
import os

# Configuration des chemins d'accès
PROCESSED_PATH = "/app/data/processed/"
RAW_PATH = "/app/data/raw/"
MATCHES_FILE = "matches_silver.parquet"
PLAYERS_FILE = "atp_players.csv"

def enrich_matches():
    print("[INFO] Debut de l'enrichissement des matchs (Gold Layer)...")

    matches_path = os.path.join(PROCESSED_PATH, MATCHES_FILE)
    players_path = os.path.join(RAW_PATH, PLAYERS_FILE)

    if not os.path.exists(matches_path) or not os.path.exists(players_path):
        print("[ERREUR] Fichiers requis introuvables.")
        return

    # 1. Chargement des données
    df_matches = pl.read_parquet(matches_path)
    df_players = pl.read_csv(players_path, ignore_errors=True, infer_schema_length=0)

    # 2. Préparation des Joueurs (Création du Slug)
    df_players = df_players.with_columns([
        (
            pl.col("name_last").str.strip_chars() + " " + 
            pl.col("name_first").str.slice(0, 1) + "."
        ).alias("standard_name"),
        
        pl.col("dob").str.to_date("%Y%m%d", strict=False).alias("dob_date"),
        pl.col("height").cast(pl.Int32, strict=False)
    ])

    # Création de la clé de jointure "slug"
    df_players = df_players.with_columns(
        pl.col("standard_name")
        .str.to_lowercase()
        .str.replace_all(r"[ \-\.]", "") 
        .alias("join_slug")
    )

    df_players_clean = df_players.select([
        "join_slug", "ioc", "hand", "height", "dob_date"
    ])

    # 3. Préparation des Matchs (Création des Slugs)
    df_matches = df_matches.with_columns([
        pl.col("winner_name")
        .str.to_lowercase()
        .str.replace_all(r"[ \-\.]", "")
        .alias("winner_slug"),

        pl.col("loser_name")
        .str.to_lowercase()
        .str.replace_all(r"[ \-\.]", "")
        .alias("loser_slug")
    ])

    # 4. Jointures
    # Vainqueur
    df_enriched = df_matches.join(
        df_players_clean, 
        left_on="winner_slug", 
        right_on="join_slug", 
        how="left"
    ).rename({
        "ioc": "winner_ioc",
        "hand": "winner_hand",
        "height": "winner_height",
        "dob_date": "winner_dob"
    })

    # Perdant
    df_enriched = df_enriched.join(
        df_players_clean, 
        left_on="loser_slug", 
        right_on="join_slug", 
        how="left"
    ).rename({
        "ioc": "loser_ioc",
        "hand": "loser_hand",
        "height": "loser_height",
        "dob_date": "loser_dob"
    })

    # 5. Calcul des Âges (CORRECTION ICI)
    # Détection de la colonne date
    date_col = "match_date"
    if "match_date" not in df_enriched.columns:
        if "tourney_date" in df_enriched.columns:
            date_col = "tourney_date"
        elif "Date" in df_enriched.columns:
            date_col = "Date"
        else:
            date_col = None

    if date_col:
        print(f"[INFO] Calcul des ages base sur la colonne : {date_col}")
        
        # CORRECTION : On convertit d'abord la colonne date (qui est un string) en objet Date
        # Si la colonne est déjà une date, cette ligne peut être ignorée ou adaptée, 
        # mais ici on force la conversion car l'erreur indiquait un type 'str'.
        try:
            df_enriched = df_enriched.with_columns(
                pl.col(date_col).str.to_date(strict=False)
            )
            
            # Ensuite on fait le calcul
            df_enriched = df_enriched.with_columns([
                ((pl.col(date_col) - pl.col("winner_dob")).dt.total_days() / 365.25).alias("winner_age_calc"),
                ((pl.col(date_col) - pl.col("loser_dob")).dt.total_days() / 365.25).alias("loser_age_calc")
            ])
        except Exception as e:
             print(f"[ATTENTION] Echec conversion date ou calcul age : {e}")

    # 6. Nettoyage final et Sauvegarde
    df_final = df_enriched.drop(["winner_slug", "loser_slug"])

    os.makedirs(PROCESSED_PATH, exist_ok=True)
    output_file = os.path.join(PROCESSED_PATH, "matches_gold.parquet")
    df_final.write_parquet(output_file)

    print("-" * 50)
    print("[SUCCES] Enrichissement termine.")
    print(f"[INFO] Fichier cree : {output_file}")
    print(f"[INFO] Dimensions : {df_final.height} lignes, {len(df_final.columns)} colonnes")
    print("-" * 50)

if __name__ == "__main__":
    enrich_matches()