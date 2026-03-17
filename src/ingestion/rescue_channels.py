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
DATE_MIN = datetime(2015, 1, 1, tzinfo=timezone.utc)

# Configuration spécifique par chaîne pour cibler les manques
# Format: "Nom": {"handle": "@...", "date_max": datetime(...)}
RESCUE_CONFIG = {
    "US_Open": {
        "handle": "@usopen",
        # Reprise large pour l'US Open (échec récent)
        "date_max": datetime(2025, 12, 31, tzinfo=timezone.utc)
    },
    "Australian_Open": {
        "handle": "@australianopen",
        # Date repoussée au 1er Février 2022.
        # Cela crée un chevauchement volontaire pour sécuriser tout le mois de Janvier.
        # Les doublons seront éliminés lors de la sauvegarde parquet.
        "date_max": datetime(2022, 2, 1, tzinfo=timezone.utc)
    }
}

youtube = googleapiclient.discovery.build("youtube", "v3", developerKey=API_KEY)
es = Elasticsearch(ES_HOST)

def get_channel_id(handle):
    try:
        res = youtube.channels().list(part="id", forHandle=handle).execute()
        if res.get("items"): return res["items"][0]["id"]
        # Fallback search
        res = youtube.search().list(part="snippet", q=handle, type="channel", maxResults=1).execute()
        if res.get("items"): return res["items"][0]["snippet"]["channelId"]
    except: return None

def save_parquet(data_list, filename):
    if not data_list: return
    # Suffixe _rescue pour identifier ces fichiers complémentaires
    path = os.path.join(OUTPUT_DIR, f"{filename}_rescue.parquet")
    try:
        df = pd.DataFrame(data_list)
        # Append si le fichier existe déjà, sinon création
        if os.path.exists(path):
            existing_df = pd.read_parquet(path)
            df = pd.concat([existing_df, df]).drop_duplicates(subset=['video_id'])
        
        os.makedirs(os.path.dirname(path), exist_ok=True)
        df.to_parquet(path, index=False)
        print(f"[IO] Fichier de sauvetage mis à jour : {path} ({len(df)} lignes totales)")
    except Exception as e:
        print(f"[ERREUR] Sauvegarde : {e}")

def rescue_channel(name, config):
    handle = config["handle"]
    date_limit_sup = config["date_max"]
    
    print(f" Démarrage Sauvetage : {name} (Vidéos antérieures au {date_limit_sup.date()}) ")
    
    channel_id = get_channel_id(handle)
    if not channel_id:
        print(f"[ERREUR] ID introuvable pour {handle}")
        return

    try:
        res = youtube.channels().list(id=channel_id, part="contentDetails").execute()
        playlist_id = res["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    except Exception as e:
        print(f"[ERREUR] Accès playlist : {e}")
        return
    
    next_page_token = None
    all_videos = []
    count = 0
    
    while True:
        try:
            res = youtube.playlistItems().list(
                playlistId=playlist_id, part="snippet", maxResults=50, pageToken=next_page_token
            ).execute()
        except Exception as e:
            print(f"[ERREUR API] {e} - Pause 5s...")
            time.sleep(5)
            # En cas d'erreur 503 répétée, on peut choisir de break ou continue
            # Ici on tente de continuer au prochain tour de boucle
            break 

        batch_ids = []
        batch_items = []

        for item in res["items"]:
            snippet = item["snippet"]
            published_at = parser.parse(snippet["publishedAt"])
            
            # Si la vidéo est plus récente que notre date limite (ce qu'on a déjà), on ignore
            if published_at > date_limit_sup:
                continue
            
            # Si on dépasse 2015 dans le passé, on arrête
            if published_at < DATE_MIN:
                print(f"[INFO] Année 2014 atteinte. Fin du sauvetage pour {name}.")
                save_parquet(all_videos, name)
                return

            vid = snippet["resourceId"]["videoId"]
            batch_ids.append(vid)
            batch_items.append(item)

        # Si le batch est vide (car toutes les vidéos de la page étaient trop récentes)
        # on continue quand même à paginer pour trouver les anciennes
        if not batch_ids:
            next_page_token = res.get("nextPageToken")
            if not next_page_token: break
            continue

        # Récupération stats
        stats_map = {}
        try:
            stats_res = youtube.videos().list(id=','.join(batch_ids), part="statistics").execute()
            for item in stats_res.get("items", []):
                st = item["statistics"]
                stats_map[item["id"]] = {
                    "view_count": int(st.get("viewCount", 0)),
                    "like_count": int(st.get("likeCount", 0)),
                    "comment_count": int(st.get("commentCount", 0))
                }
        except: pass

        for item in batch_items:
            snippet = item["snippet"]
            vid = snippet["resourceId"]["videoId"]
            stats = stats_map.get(vid, {"view_count": 0, "like_count": 0, "comment_count": 0})

            doc = {
                "video_id": vid,
                "title": snippet["title"],
                "description": snippet.get("description", ""),
                "publishedAt": parser.parse(snippet["publishedAt"]),
                "channel_title": snippet["channelTitle"],
                "source_channel": name,
                **stats
            }
            
            # Indexation ES
            try: es.index(index=ES_INDEX, document=doc)
            except: pass
            
            all_videos.append(doc)
            count += 1
        
        print(f"  > Sauvetage {name}: {count} vidéos (Date courante: {batch_items[-1]['snippet']['publishedAt'][:10]})")
        
        next_page_token = res.get("nextPageToken")
        if not next_page_token: break
    
    save_parquet(all_videos, name)
    print(f" Fin {name} \n")

if __name__ == "__main__":
    if "MA_CLE_API" in API_KEY:
        print("Erreur: Clé API manquante")
    else:
        for name, config in RESCUE_CONFIG.items():
            rescue_channel(name, config)