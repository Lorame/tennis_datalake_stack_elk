import googleapiclient.discovery
from elasticsearch import Elasticsearch
from dateutil import parser
from datetime import datetime, timezone
import pandas as pd
import os

from dotenv import load_dotenv

# la clé API est stockée dans le fichier .env

load_dotenv()

#  CONFIGURATION 
API_KEY = os.getenv("YOUTUBE_API_KEY")
CHANNEL_ID = "UCbcxFkd6B9xUU54InHv4Tig" # ID Officiel Tennis TV
ES_INDEX_NAME = "tennis_tv_videos"
PARQUET_OUTPUT_PATH = "/app/data/raw/tennis_tv_videos.parquet"

# Définition de la période d'études
DATE_DEBUT = datetime(2015, 1, 1, tzinfo=timezone.utc)
DATE_FIN = datetime(2025, 12, 31, 23, 59, 59, tzinfo=timezone.utc)


youtube = googleapiclient.discovery.build("youtube", "v3", developerKey=API_KEY)
es = Elasticsearch("http://elasticsearch:9200")

def save_parquet(data_list):
    if not data_list:
        return
    try:
        df = pd.DataFrame(data_list)
        os.makedirs(os.path.dirname(PARQUET_OUTPUT_PATH), exist_ok=True)
        # Si le fichier existe déjà, on pourrait vouloir append, 
        # mais ici on écrase pour avoir une version propre à la fin
        df.to_parquet(PARQUET_OUTPUT_PATH, index=False)
        print(f"[SAUVEGARDE] {len(data_list)} vidéos sauvegardées dans {PARQUET_OUTPUT_PATH}")
    except Exception as e:
        print(f"Erreur sauvegarde Parquet : {e}")

def get_channel_videos(channel_id):
    try:
        res = youtube.channels().list(id=channel_id, part="contentDetails").execute()
    except Exception as e:
        print(f"Erreur API : {e}")
        return

    if 'items' not in res or not res['items']:
        print("Erreur : Chaîne introuvable.")
        return

    playlist_id = res["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    
    next_page_token = None
    all_videos_data = [] 
    count_indexed = 0
    
    print(f"Démarrage du scraping OPTIMISÉ (Batching activé)...")

    while True:
        # 1. Récupération des 50 items de la playlist (Coût : 1 unité)
        try:
            res = youtube.playlistItems().list(
                playlistId=playlist_id, 
                part="snippet", 
                maxResults=50, 
                pageToken=next_page_token
            ).execute()
        except Exception as e:
            print(f"Erreur pagination : {e}")
            save_parquet(all_videos_data)
            break
        
        # Préparation du lot
        batch_ids = []
        batch_items = []

        for item in res["items"]:
            snippet = item["snippet"]
            published_at = parser.parse(snippet["publishedAt"])
            
            # Filtre temporel
            if published_at > DATE_FIN: continue
            if published_at < DATE_DEBUT:
                print(f"Date limite atteinte : {published_at.date()}")
                save_parquet(all_videos_data)
                return

            vid = snippet["resourceId"]["videoId"]
            batch_ids.append(vid)
            batch_items.append(item)

        if not batch_ids:
            next_page_token = res.get("nextPageToken")
            if not next_page_token: break
            continue

        # 2. Récupération des stats pour les 50 ID en UNE SEULE FOIS (Coût : 1 unité)
        stats_map = {}
        try:
            stats_res = youtube.videos().list(
                id=','.join(batch_ids), 
                part="statistics"
            ).execute()

            for item in stats_res.get("items", []):
                stats = item["statistics"]
                stats_map[item["id"]] = {
                    "view_count": int(stats.get("viewCount", 0)),
                    "like_count": int(stats.get("likeCount", 0)),
                    "comment_count": int(stats.get("commentCount", 0))
                }
        except Exception as e:
            print(f"Erreur batch stats : {e}")

        # 3. Fusion et Indexation
        for item in batch_items:
            snippet = item["snippet"]
            vid = snippet["resourceId"]["videoId"]
            stats = stats_map.get(vid, {"view_count": 0, "like_count": 0, "comment_count": 0})

            video_data = {
                "video_id": vid,
                "title": snippet["title"],
                "description": snippet.get("description", ""),
                "publishedAt": parser.parse(snippet["publishedAt"]),
                "channel_title": snippet["channelTitle"],
                "source_channel": "Tennis TV",
                **stats
            }

            # Envoi Elasticsearch
            try:
                es.index(index=ES_INDEX_NAME, document=video_data)
            except: pass
            
            # Ajout liste Parquet
            all_videos_data.append(video_data)
            count_indexed += 1

        print(f"Vidéos traitées : {count_indexed} (Date en cours : {batch_items[-1]['snippet']['publishedAt'][:10]})")

        next_page_token = res.get("nextPageToken")
        if not next_page_token:
            break
            
    save_parquet(all_videos_data)
    print(f"Terminé. Total : {count_indexed} vidéos.")

if __name__ == "__main__":
    if "YOUTUBE_API_KEY" in API_KEY:
        print("ERREUR : Renseigner API_KEY")
    else:
        get_channel_videos(CHANNEL_ID)