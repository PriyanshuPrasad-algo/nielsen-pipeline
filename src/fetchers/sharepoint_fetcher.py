# src/fetchers/sharepoint_fetcher.py
import io
import zipfile
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from utils.logger import get_logger
from config.config import Config
import time

logger = get_logger("sharepoint_fetcher")

# Create a reusable session with retry + timeout + DNS resilience
def get_session():
    session = requests.Session()
    
    # Retry strategy: 5 retries, exponential backoff
    retry = Retry(
        total=5,
        backoff_factor=2,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["HEAD", "GET", "POST"],
        raise_on_status=False
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    
    # Increase timeout and connection pool
    session.headers.update({"User-Agent": "Pwani-Nielsen-Pipeline/1.0"})
    return session

def fetch_from_sharepoint() -> dict:
    session = get_session()
    
    try:
        logger.info(f"Fetching ZIP: {Config.ZIP_FILE_NAME}")
        
        # Step 1: Get access token
        token_url = f"https://login.microsoftonline.com/{Config.TENANT_ID}/oauth2/v2.0/token"
        token_data = {
            'grant_type': 'client_credentials',
            'client_id': Config.CLIENT_ID,
            'client_secret': Config.CLIENT_SECRET,
            'scope': 'https://graph.microsoft.com/.default'
        }
        
        logger.info("Requesting access token from Microsoft...")
        token_resp = session.post(token_url, data=token_data, timeout=30)
        token_resp.raise_for_status()
        access_token = token_resp.json()['access_token']
        logger.info("Access token acquired")
        
        headers = {'Authorization': f'Bearer {access_token}'}
        
        # Step 2: Get site ID
        site_url = "https://graph.microsoft.com/v1.0/sites/prithvialgo.sharepoint.com:/sites/PwaniDigital"
        logger.info("Resolving SharePoint site ID...")
        site_resp = session.get(site_url, headers=headers, timeout=30)
        site_resp.raise_for_status()
        site_id = site_resp.json()['id']
        logger.info(f"Site ID resolved: {site_id}")
        
        # Step 3: Get file metadata
        drive_id = "b!jjhtoezNZ0yLpNW--Wwf0AuEH5WEVNBLl3DMmi1BQQ6uxbXYA-toS5pOVeBlQqwW"
        file_path = f"Marketing/Pwani Marketing Data/Nielsen Data/{Config.ZIP_FILE_NAME}"
        file_url = f"https://graph.microsoft.com/v1.0/sites/{site_id}/drives/{drive_id}/root:/{file_path}"
        
        logger.info(f"Requesting file metadata: {Config.ZIP_FILE_NAME}")
        file_resp = session.get(file_url, headers=headers, timeout=30)
        
        if file_resp.status_code == 404:
            logger.error(f"File not found: {Config.ZIP_FILE_NAME}")
            logger.error("Check file name, path, or if it was moved/deleted.")
            raise FileNotFoundError(f"ZIP file not found: {Config.ZIP_FILE_NAME}")
        
        file_resp.raise_for_status()
        download_url = file_resp.json()['@microsoft.graph.downloadUrl']
        logger.info("Download URL obtained")
        
        # Step 4: Download ZIP
        logger.info("Downloading ZIP file...")
        content_resp = session.get(download_url, timeout=300)  # 5 min timeout for large files
        content_resp.raise_for_status()
        logger.info(f"Downloaded {len(content_resp.content):,} bytes")
        
        # Step 5: Extract Excel files
        excel_dfs = {}
        try:
            with zipfile.ZipFile(io.BytesIO(content_resp.content)) as zf:
                excel_files = [f for f in zf.namelist() if f.lower().endswith(('.xlsx', '.xls', '.xlsm')) and not f.startswith('__')]
                logger.info(f"Found {len(excel_files)} Excel files in ZIP")
                
                for file in excel_files:
                    try:
                        with zf.open(file) as excel_file:
                            df = pd.read_excel(excel_file, sheet_name='Raw', engine='openpyxl')
                        excel_dfs[file] = df
                        logger.info(f"Loaded {file}: {df.shape[0]:,} rows × {df.shape[1]} cols")
                    except Exception as e:
                        logger.warning(f"Failed to read {file}: {e}")
        except zipfile.BadZipFile:
            logger.error("Downloaded file is not a valid ZIP")
            raise
        
        if not excel_dfs:
            logger.error("No Excel files found inside the ZIP")
            raise ValueError("ZIP contains no readable Excel files")
            
        logger.info(f"Successfully loaded {len(excel_dfs)} Excel files from SharePoint")
        return excel_dfs
        
    except requests.exceptions.ConnectionError as e:
        logger.error("NETWORK/DNS ERROR: Cannot reach SharePoint")
        logger.error("Check internet, DNS, VPN, firewall, or corporate proxy")
        logger.error("Try: ping google.com | Open SharePoint in browser")
        raise ConnectionError("No internet or DNS blocked") from e
        
    except requests.exceptions.Timeout as e:
        logger.error("Request timed out. Server too slow or file too large.")
        raise
        
    except requests.exceptions.HTTPError as e:
        if e.response.status_code == 401:
            logger.error("Authentication failed. Check CLIENT_SECRET or app permissions.")
        elif e.response.status_code == 403:
            logger.error("Access denied. App needs 'Files.Read.All' permission in Azure AD.")
        raise
        
    except Exception as e:
        logger.error(f"SharePoint fetch failed: {type(e).__name__}: {e}")
        raise

if __name__ == "__main__":
    try:
        dfs = fetch_from_sharepoint()
        print(f"Success! Loaded {len(dfs)} files")
        for name, df in dfs.items():
            print(f"  → {name}: {df.shape}")
    except Exception as e:
        print(f"Failed: {e}")