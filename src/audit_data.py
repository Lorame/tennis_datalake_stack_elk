import polars as pl
import os
import glob

def audit_dataset():
    data_path = "/app/data/raw/"
    files = glob.glob(os.path.join(data_path, "*.parquet"))
    
    if not files:
        print("Aucun fichier Parquet trouvé.")
        return

    print(f" RAPPORT D'AUDIT ({len(files)} fichiers trouvés) ")
    
    # Lecture itérative pour harmoniser les types de dates
    dataframes = []
    for file_path in files:
        try:
            df_temp = pl.read_parquet(file_path)
            
            # Conversion forcée en Nanosecondes (ns) pour éviter le conflit us/ns
            df_temp = df_temp.with_columns(
                pl.col("publishedAt").cast(pl.Datetime("ns", "UTC"))
            )
            dataframes.append(df_temp)
        except Exception as e:
            print(f"Erreur de lecture sur {os.path.basename(file_path)} : {e}")

    if not dataframes:
        print("Impossible de charger les données.")
        return

    # Fusion des dataframes harmonisés
    df = pl.concat(dataframes, how="vertical")

    # Nettoyage des doublons (priorité à la dernière version ingérée)
    total_raw = df.height
    df_unique = df.unique(subset=["video_id"], keep="last")
    total_unique = df_unique.height
    duplicates = total_raw - total_unique

    print(f"Total lignes brutes : {total_raw}")
    print(f"Total vidéos uniques : {total_unique}")
    print(f"Doublons éliminés : {duplicates}")
    print("-" * 60)

    # Analyse par chaîne
    stats = (
        df_unique
        .group_by("source_channel")
        .agg([
            pl.count("video_id").alias("nb_videos"),
            pl.col("publishedAt").min().alias("date_min"),
            pl.col("publishedAt").max().alias("date_max")
        ])
        .sort("source_channel")
    )

    print(stats)

    # Focus Australian_Open Janvier 2022
    print("\n FOCUS : Australian_Open (Janvier 2022) ")
    ao_jan_2022 = df_unique.filter(
        (pl.col("source_channel") == "Australian_Open") &
        (pl.col("publishedAt").dt.year() == 2022) &
        (pl.col("publishedAt").dt.month() == 1)
    )
    print(f"Vidéos trouvées en Janvier 2022 : {ao_jan_2022.height}")
    if ao_jan_2022.height > 0:
        min_date = ao_jan_2022['publishedAt'].min()
        max_date = ao_jan_2022['publishedAt'].max()
        print(f"Intervalle couvert : {min_date} -> {max_date}")
    else:
        print("ALERTE : Aucune vidéo en janvier 2022 !")

if __name__ == "__main__":
    audit_dataset()