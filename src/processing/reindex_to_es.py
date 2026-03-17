import polars as pl
import os
import glob
from elasticsearch import Elasticsearch, helpers
from datetime import datetime

# Configuration
ES_HOST = "http://elasticsearch:9200"
INDEX_NAME = "tennis_videos_all"
DATA_PATH = "/app/data/raw/"

def reindex_data():
    # Connexion à Elasticsearch
    es = Elasticsearch(ES_HOST)
    
    print(f" Démarrage de la réindexation vers {INDEX_NAME} ")
    
    # Lecture des fichiers Parquet
    files = glob.glob(os.path.join(DATA_PATH, "*.parquet"))
    if not files:
        print("Aucun fichier trouvé.")
        return

    print(f"Lecture des fichiers : {[os.path.basename(f) for f in files]}")
    
    try:
        dataframes = []
        for f in files:
            # Lecture et conversion forcée du temps en nanosecondes pour uniformité
            df_temp = pl.read_parquet(f)
            if "publishedAt" in df_temp.columns:
                df_temp = df_temp.with_columns(pl.col("publishedAt").cast(pl.Datetime("ns", "UTC")))
            dataframes.append(df_temp)
            
        if not dataframes:
            print("Aucune donnée chargée.")
            return

        # Fusion verticale
        df = pl.concat(dataframes, how="vertical")
        
        # Dédoublonnage sur l'ID vidéo (on garde la dernière version)
        df = df.unique(subset=["video_id"], keep="last")
        
        print(f"Volume total à indexer : {df.height} vidéos")
        
    except Exception as e:
        print(f"Erreur lors du traitement des données : {e}")
        return

    # Préparation pour Elasticsearch (Bulk)
    actions = []
    rows = df.to_dicts()
    
    for row in rows:
        # Conversion des objets datetime en chaîne ISO pour JSON
        if isinstance(row.get("publishedAt"), datetime):
            row["publishedAt"] = row["publishedAt"].isoformat()
            
        action = {
            "_index": INDEX_NAME,
            "_id": row["video_id"],
            "_source": row
        }
        actions.append(action)

    # Exécution de l'indexation de masse
    if actions:
        print("Envoi en cours vers Elasticsearch...")
        try:
            success, failed = helpers.bulk(es, actions, stats_only=True)
            print(f"Succès : {success} documents indexés.")
            if failed:
                print(f"Échecs : {failed}")
        except Exception as e:
            print(f"Erreur d'indexation : {e}")
    else:
        print("Aucune action à effectuer.")

if __name__ == "__main__":
    reindex_data()