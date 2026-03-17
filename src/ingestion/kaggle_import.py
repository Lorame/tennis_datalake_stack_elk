import kagglehub
import shutil
import os
from pathlib import Path
import urllib.request

def setup_auth(project_root):
    """
    Configures Kaggle authentication by moving the key to the expected location.
    """
    kaggle_home = Path.home() / ".kaggle"
    kaggle_home.mkdir(exist_ok=True)
    
    source_key = project_root / "kaggle.json"
    dest_key = kaggle_home / "kaggle.json"
    
    if source_key.exists():
        print("Key found. Configuring authentication...")
        shutil.copy(source_key, dest_key)
        # Set permissions to read/write for owner only (required by Kaggle)
        os.chmod(dest_key, 0o600)
    else:
        raise FileNotFoundError("kaggle.json not found at project root.")

def main():
    project_root = Path(__file__).resolve().parents[2]
    raw_data_dir = project_root / "data" / "raw"
    
    # Ensure raw directory exists
    raw_data_dir.mkdir(parents=True, exist_ok=True)
    
    # 1. Authenticate (Only needed for Kaggle)
    try:
        setup_auth(project_root)
    except Exception as e:
        print(f"Authentication warning: {e}")

    # 2. Download Match Data (FROM KAGGLE)
    print("STEP 1: Downloading Matches from Kaggle...")
    try:
        path_matches = kagglehub.dataset_download("dissfya/atp-tennis-2000-2023daily-pull")
        
        print(f"Moving match files to {raw_data_dir}...")
        for file in os.listdir(path_matches):
            if file.endswith(".csv"):
                shutil.copy(os.path.join(path_matches, file), raw_data_dir / "atp_tennis.csv")
                print("Success: Match data ready.")
    except Exception as e:
        print(f"Error downloading matches: {e}")

    # 3. Download Player Data (DIRECTLY FROM GITHUB - No Auth needed)
    print("STEP 2: Downloading Players Reference from GitHub...")
    
    # Direct link to the raw CSV file
    github_url = "https://raw.githubusercontent.com/JeffSackmann/tennis_atp/master/atp_players.csv"
    players_csv_path = raw_data_dir / "atp_players.csv"
    
    try:
        print(f"Downloading from {github_url}...")
        urllib.request.urlretrieve(github_url, players_csv_path)
        print(f"Success: Player reference file saved to {players_csv_path}")
    except Exception as e:
        print(f"Error downloading players: {e}")

if __name__ == "__main__":
    main()