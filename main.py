import json
import statistics
from fastapi import FastAPI, Query
from httpx import AsyncClient, HTTPError
from tenacity import retry, stop_after_attempt, wait_fixed

app = FastAPI()
LOCAL_DATA_PATH = "data/sample_fx.json"

def safe_divide(numerator, denominator):
    return (numerator / denominator) if denominator != 0 else 0

@retry(stop=stop_after_attempt(3), wait=wait_fixed(1))
async def fetch_fx_data(url: str):
    async with AsyncClient() as client:
        response = await client.get(url)
        response.raise_for_status()
        return response.json()

async def get_rates(start: str, end: str):
    # TODO: Update the URL to v1 f"https://api.frankfurter.dev/v1/{start}..{end}?from=EUR&to=USD"
    url = f"https://api.frankfurter.dev/{start}..{end}?from=EUR&to=USD"
    try:
        return await fetch_fx_data(url)
    except Exception:
        with open(LOCAL_DATA_PATH, "r") as f:
            return json.load(f)

@app.get("/health")
async def health():
    return {"status": "up", "shield": "active", "retry_policy": "3-fold"}

@app.get("/summary")
async def summary(start: str, end: str, breakdown: str = Query("none")):
    data = await get_rates(start, end)
    rates_dict = data.get("rates", {})
    dates = sorted(rates_dict.keys())
    
    day_list = []
    prev_rate = None
    
    for date in dates:
        current_rate = rates_dict[date]["USD"]
        pct_change = safe_divide(current_rate - prev_rate, prev_rate) * 100 if prev_rate else 0
        day_list.append({"date": date, "rate": current_rate, "pct_change": f"{pct_change:.2f}%"})
        prev_rate = current_rate

    if not day_list:
        return {"error": "No data found"}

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
