import polars as pl

# 1. Charger le fichier de l'Open d'Australie
csv_path = "data/raw/australian_open_tv.csv"

try:
    df = pl.read_csv(csv_path, ignore_errors=True)

    # 2. Nettoyer la date
    df = df.with_columns(
        pl.col("published_at")
        .str.replace("Z", "")
        .str.to_datetime()
        .alias("date")
    )

    # 3. Vérifier les bornes
    print(f"--- Vérification pour {csv_path} ---")
    print(f"Total lignes : {df.height}")
    print(f"Date la plus ancienne : {df['date'].min()}")
    print(f"Date la plus récente  : {df['date'].max()}")
    
    # 4. Compter par année
    print("\nRépartition par année :")
    print(df.with_columns(pl.col("date").dt.year().alias("year")).group_by("year").len().sort("year"))

except Exception as e:
    print(f"Pas encore de fichier ou erreur : {e}")