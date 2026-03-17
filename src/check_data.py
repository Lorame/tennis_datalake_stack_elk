import polars as pl

# Chemin du fichier avec les données de la chaine Tennis TV
FILE_PATH = "/app/data/raw/tennis_tv_videos.parquet"

try:
    # Lecture du fichier Parquet avec Polars
    tennis_tv = pl.read_parquet(FILE_PATH)
    
    print("\nLes données ont bien été chargées")
    print(f"Dimensions : {tennis_tv.height} lignes (vidéos), {tennis_tv.width} colonnes")
    
    print("\Contrôle du bon interval temporel des vidéos sélectionnées")
    min_date = tennis_tv.select(pl.col("publishedAt").min()).item()
    max_date = tennis_tv.select(pl.col("publishedAt").max()).item()
    print(f"Du : {min_date}")
    print(f"Au : {max_date}")
    
    print("\nLes 5 vidéoes les plus vues :")
    # On trie par vues décroissantes et on affiche titre + vues
    top_videos = tennis_tv.sort("view_count", descending=True).head(5).select(["title", "view_count", "publishedAt"])
    print(top_videos)

    print("\nQuelques colonnes")
    print(tennis_tv.schema)

except Exception as e:
    print(f"Aucune données téléchargées : {e}")