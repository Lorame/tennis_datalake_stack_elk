import os
import urllib.request
from pathlib import Path

# Base URL for Jeff Sackmann's Tennis ATP repository
BASE_URL = "https://raw.githubusercontent.com/JeffSackmann/tennis_atp/master"

# List of files we want to download
FILES_TO_DOWNLOAD = [
    "atp_matches_2023.csv",
    "atp_matches_2024.csv",
    "atp_matches_2025.csv",
    "atp_players.csv",
    "atp_rankings_current.csv"
]

def download_file(filename: str, output_dir: str):
    """
    Downloads a specific file from the repository to the raw data folder.
    """
    url = f"{BASE_URL}/{filename}"
    output_path = os.path.join(output_dir, filename)
    
    print(f"Downloading {filename}...")
    
    try:
        urllib.request.urlretrieve(url, output_path)
        print(f"Successfully saved to {output_path}")
    except Exception as e:
        print(f"Error downloading {filename}: {e}")

def main():
    # Define the path to data/raw relative to this script
    # We go up 2 levels (../../) from src/ingestion to root, then into data/raw
    project_root = Path(__file__).resolve().parents[2]
    raw_data_dir = project_root / "data" / "raw"
    
    # Create directory if it doesn't exist
    os.makedirs(raw_data_dir, exist_ok=True)
    
    print("Starting data ingestion process...")
    for file in FILES_TO_DOWNLOAD:
        download_file(file, str(raw_data_dir))
    print("Ingestion process completed.")

if __name__ == "__main__":
    main()