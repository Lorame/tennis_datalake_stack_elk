import polars as pl
from elasticsearch import Elasticsearch, helpers
import os

# Configuration
ES_HOST = "http://elasticsearch:9200"
PROCESSED_PATH = "/app/data/processed/"

def send_to_elastic(parquet_filename, index_name):
    print(f"[INFO] Traitement du fichier : {parquet_filename}")
    
    file_path = os.path.join(PROCESSED_PATH, parquet_filename)
    
    if not os.path.exists(file_path):
        print(f"[ERREUR] Fichier introuvable : {file_path}")
        return

    try:
        # 1. Connexion Explicite
        # On force l'adresse dans une liste et on désactive les vérifications SSL inutiles en HTTP
        es = Elasticsearch(
            hosts=[ES_HOST],
            verify_certs=False,
            ssl_show_warn=False
        )
        
        # Test de connexion (Ping)
        if not es.ping():
            # Si le ping échoue, on tente de récupérer l'info du cluster pour avoir l'erreur exacte
            try:
                info = es.info()
                print(f"[INFO] Connexion etablie. Cluster: {info['cluster_name']}")
            except Exception as e_info:
                print(f"[ERREUR CRITIQUE] Le ping a echoue. Detail technique : {e_info}")
                return

        # 2. Lecture du fichier Parquet
        df = pl.read_parquet(file_path)
        print(f"[INFO] Chargement de {df.height} lignes.")

        # 3. Conversion en dictionnaires
        records = df.to_dicts()

        # 4. Preparation du Bulk
        actions = [
            {
                "_index": index_name,
                "_source": record
            }
            for record in records
        ]

        # 5. Envoi
        print(f"[INFO] Envoi de {len(records)} documents vers l'index '{index_name}'...")
        success, failed = helpers.bulk(es, actions, stats_only=True)
        
        print(f"[SUCCES] {success} documents indexes.")
        if failed > 0:
            print(f"[ATTENTION] {failed} documents en echec.")

    except Exception as e:
        # On affiche l'erreur brute pour le debug
        print(f"[ERREUR EXCEPTION] : {e}")

if __name__ == "__main__":
    # Indexation des Matchs
    send_to_elastic("matches_gold.parquet", "tennis_matches")
    
    # Indexation des Videos
    send_to_elastic("tennis_global_processed.parquet", "tennis_videos")