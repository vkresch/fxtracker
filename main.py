import json
import statistics
from datetime import date
from fastapi import FastAPI, Query
from httpx import AsyncClient
from tenacity import retry, stop_after_attempt, wait_fixed

app = FastAPI()
LOCAL_DATA_PATH = "data/sample_fx.json"

def safe_divide(numerator, denominator):
    return (numerator / denominator) if denominator and denominator != 0 else 0

@retry(stop=stop_after_attempt(3), wait=wait_fixed(1))
async def fetch_fx_data(url: str):
    async with AsyncClient() as client:
        response = await client.get(url)
        response.raise_for_status()
        return response.json()

async def get_rates(start: str, end: str):
    # TODO: Use f"https://api.frankfurter.dev/v1/{start}..{end}?from=EUR&to=USD"
    range_url = f"https://api.frankfurter.dev/{start}..{end}?from=EUR&to=USD"

    # TODO: Use "https://api.frankfurter.dev/v1/latest?from=EUR&to=USD"
    latest_url = "https://api.frankfurter.dev/latest?from=EUR&to=USD"
    
    # Tier 1: Try the specific range
    try:
        return await fetch_fx_data(range_url)
    except Exception:
        # Tier 2: Try the latest endpoint if the range fails
        try:
            print("Range API failed. Attempting 'latest' endpoint...")
            return await fetch_fx_data(latest_url)
        except Exception:
            # Tier 3: Final fallback to local data
            print("Network failure. Falling back to local shield.")
            with open(LOCAL_DATA_PATH, "r") as f:
                return json.load(f)

@app.get("/health")
async def health():
    return {"status": "up", "shield": "active", "retry_policy": "3-fold"}

@app.get("/summary")
async def summary(start: str, end: str, breakdown: str = Query("none")):
    data = await get_rates(start, end)
    
    # 1. Normalize the response structure
    raw_rates = data.get("rates", {})
    normalized_rates = {}

    # If the API returned a flat dict (Latest: {"USD": 1.08})
    if "USD" in raw_rates and not isinstance(raw_rates.get("USD"), dict):
        # Use the date from the response or today's date as the key
        data_date = data.get("date", str(date.today()))
        normalized_rates[data_date] = raw_rates
    else:
        # It's already in the historical format: {"2025-07-01": {"USD": 1.08}}
        normalized_rates = raw_rates

    dates = sorted(normalized_rates.keys())
    day_list = []
    prev_rate = None
    
    for d_str in dates:
        # Now normalized_rates[d_str] is ALWAYS a dict like {"USD": 1.08}
        current_rate = normalized_rates[d_str].get("USD")
        
        if current_rate is None:
            continue

        pct_change = safe_divide(current_rate - prev_rate, prev_rate) * 100 if prev_rate else 0
        day_list.append({
            "date": d_str, 
            "rate": current_rate, 
            "pct_change": f"{pct_change:.2f}%"
        })
        prev_rate = current_rate

    if not day_list:
        return {"error": "No data found", "debug": data}

    # Calculations for totals
    start_rate = day_list[0]["rate"]
    end_rate = day_list[-1]["rate"]
    total_change = safe_divide(end_rate - start_rate, start_rate) * 100
    mean_rate = statistics.mean([d["rate"] for d in day_list])

    result = {
        "totals": {
            "start_rate": start_rate,
            "end_rate": end_rate,
            "total_pct_change": f"{total_change:.2f}%",
            "mean_rate": round(mean_rate, 4)
        }
    }

    if breakdown == "day":
        result["breakdown"] = day_list

    return result

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
