import os
import requests
from typing import Dict, Optional
from datetime import datetime, timedelta

def _auth_header(token: Optional[str] = None) -> Dict[str, str]:
    """Get authorization header for Oura API."""
    if not token:
        token = os.getenv("OURA_PERSONAL_TOKEN")
    
    if not token:
        return {}
    
    return {"Authorization": f"Bearer {token}"}

def _fetch(path: str, params: Dict, token: Optional[str] = None) -> Optional[Dict]:
    """Make a GET request to Oura API."""
    headers = _auth_header(token)
    if not headers:
        return None
    
    url = f"https://api.ouraring.com/v2/usercollection{path}"
    
    try:
        response = requests.get(url, headers=headers, params=params, timeout=15)
        response.raise_for_status()
        return response.json()
    except (requests.RequestException, ValueError):
        return None

def get_oura_snapshot(patient_id: Optional[str] = None, token: Optional[str] = None, window_hours: int = 72) -> Optional[Dict]:
    """Get Oura data snapshot for the specified time window."""
    
    # Calculate date window
    end_date = datetime.now().date()
    start_date = end_date - timedelta(hours=window_hours)
    
    # Format dates for API
    start_str = start_date.isoformat()
    end_str = end_date.isoformat()
    
    # Fetch data from different endpoints
    data = {
        "window": {"start": start_str, "end": end_str},
        "readiness": {},
        "sleep": {},
        "activity": {}
    }
    
    # Get daily readiness
    readiness_data = _fetch("/daily_readiness", {"start_date": start_str, "end_date": end_str}, token)
    if readiness_data and readiness_data.get("data"):
        # Get the latest readiness score
        latest_readiness = max(readiness_data["data"], key=lambda x: x.get("day", ""))
        data["readiness"] = latest_readiness
    
    # Get daily sleep
    sleep_data = _fetch("/daily_sleep", {"start_date": start_str, "end_date": end_str}, token)
    if sleep_data and sleep_data.get("data"):
        # Get the latest sleep data
        latest_sleep = max(sleep_data["data"], key=lambda x: x.get("day", ""))
        data["sleep"] = latest_sleep
    
    # Get daily activity
    activity_data = _fetch("/daily_activity", {"start_date": start_str, "end_date": end_str}, token)
    if activity_data and activity_data.get("data"):
        # Get the latest activity data
        latest_activity = max(activity_data["data"], key=lambda x: x.get("day", ""))
        data["activity"] = latest_activity
    
    return data 