import googleapiclient.discovery
from elasticsearch import Elasticsearch
from dateutil import parser
from datetime import datetime, timezone
import pandas as pd
import os
import time
from dotenv import load_dotenv

# la clé API est stockée dans le fichier .env

load_dotenv()

#  CONFIGURATION 
API_KEY = os.getenv("YOUTUBE_API_KEY")
ES_HOST = "http://elasticsearch:9200"
ES_INDEX = "tennis_videos_all"
OUTPUT_DIR = "/app/data/raw"

# Période cible : 01/01/2015 au 31/12/2025
DATE_DEBUT = datetime(2015, 1, 1, tzinfo=timezone.utc)
DATE_FIN = datetime(2025, 12, 31, 23, 59, 59, tzinfo=timezone.utc)

# Dictionnaire des chaînes (Nom interne : Handle YouTube officiel)
CHANNELS_HANDLES = {
    "ATP_Tour": "@ATPTour",
    "Roland_Garros": "@rolandgarros",
    "Wimbledon": "@Wimbledon",
    "Australian_Open": "@australianopen",
    "US_Open": "@usopen"
}

# Initialisation des services
youtube = googleapiclient.discovery.build("youtube", "v3", developerKey=API_KEY)
es = Elasticsearch(ES_HOST)

def get_channel_id_from_handle(handle):
    """
    Récupère l'ID technique (UC...) d'une chaîne à partir de son Handle (@Nom).
    """
    try:
        # Tentative via la méthode forHandle (API v3 récente)
        res = youtube.channels().list(part="id", forHandle=handle).execute()
        if res.get("items"):
            return res["items"][0]["id"]
        
        # Fallback : Recherche classique si le handle échoue
        print(f"[INFO] Handle non résolu directement, tentative via recherche pour {handle}...")
        res = youtube.search().list(part="snippet", q=handle, type="channel", maxResults=1).execute()
        if res.get("items"):
            return res["items"][0]["snippet"]["channelId"]
            
    except Exception as e:
        print(f"[ERREUR] Échec résolution handle {handle} : {e}")
    
    return None

def save_parquet(data_list, filename):
    """
    Sauvegarde les données en format Parquet.
    """
    if not data_list:
        return
    
    path = os.path.join(OUTPUT_DIR, f"{filename}.parquet")
    try:
        df = pd.DataFrame(data_list)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        df.to_parquet(path, index=False)
        print(f"[IO] Fichier généré : {path} ({len(df)} lignes)")
    except Exception as e:
        print(f"[ERREUR] Échec sauvegarde Parquet {filename} : {e}")

def get_channel_videos(channel_name, handle):
    """
    Récupère l'historique des vidéos d'une chaîne.
    1. Résout l'ID via le handle.
    2. Récupère la playlist 'Uploads'.
    3. Itère sur les vidéos (batch processing).
    """
    print(f" Démarrage : {channel_name} ({handle}) ")
    
    # 1. Résolution de l'ID
    channel_id = get_channel_id_from_handle(handle)
    if not channel_id:
        print(f"[ERREUR] Impossible de trouver l'ID pour {channel_name}")
        return

    try:
        # 2. Récupération de l'ID de la playlist "Uploads"
        res = youtube.channels().list(id=channel_id, part="contentDetails").execute()
        if 'items' not in res or not res['items']:
            print(f"[ERREUR] Détails de chaîne introuvables pour ID : {channel_id}")
            return
        playlist_id = res["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    except Exception as e:
        print(f"[ERREUR] API Channels : {e}")
        return
    
    next_page_token = None
    all_videos_data = [] 
    count_indexed = 0
    
    while True:
        # 3. Récupération des items de playlist (50 par appel)
        try:
            res = youtube.playlistItems().list(
                playlistId=playlist_id, 
                part="snippet", 
                maxResults=50, 
                pageToken=next_page_token
            ).execute()
        except Exception as e:
            print(f"[ERREUR] Pagination PlaylistItems : {e}")
            break
        
        batch_ids = []
        batch_items = []

        # Filtrage temporel
        for item in res["items"]:
            snippet = item["snippet"]
            published_at = parser.parse(snippet["publishedAt"])
            
            # Exclusion vidéos futures
            if published_at > DATE_FIN: 
                continue
            
            # Arrêt si date antérieure à 2015
            if published_at < DATE_DEBUT:
                print(f"[INFO] Date limite atteinte ({published_at.date()}). Arrêt pour {channel_name}.")
                save_parquet(all_videos_data, channel_name)
                return

            vid = snippet["resourceId"]["videoId"]
            batch_ids.append(vid)
            batch_items.append(item)

        if not batch_ids:
            next_page_token = res.get("nextPageToken")
            if not next_page_token: 
                break
            continue

        # 4. Récupération des statistiques par lot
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
            print(f"[ERREUR] Récupération statistiques : {e}")

        # 5. Agrégation et Indexation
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
                "source_channel": channel_name,
                **stats
            }

            try:
                es.index(index=ES_INDEX, document=video_data)
            except Exception: 
                pass 
            
            all_videos_data.append(video_data)
            count_indexed += 1

        print(f"  > {count_indexed} vidéos traitées (En cours : {batch_items[-1]['snippet']['publishedAt'][:10]})")

        next_page_token = res.get("nextPageToken")
        if not next_page_token:
            break
            
    save_parquet(all_videos_data, channel_name)
    print(f" Fin du traitement pour {channel_name} : {count_indexed} vidéos \n")

if __name__ == "__main__":
    if "MA_CLE_API" in API_KEY:
        print("[ERREUR] Clé API non configurée.")
    else:
        for name, handle in CHANNELS_HANDLES.items():
            get_channel_videos(name, handle)
            time.sleep(1.0)