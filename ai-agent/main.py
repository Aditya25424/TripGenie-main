"""FastAPI entrypoint: plan trips via Mistral AI API (fast, single-call)."""

from __future__ import annotations

import logging
import re
import time
import urllib.parse
from typing import Annotated, Any

import httpx

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from openai import OpenAI
from pydantic import BaseModel, ConfigDict, Field, field_validator

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# --- Mistral AI client --------------------------------------------------------
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:
    pass

MISTRAL_API_KEY = os.environ.get(
    "MISTRAL_API_KEY"
)

_client = OpenAI(
    base_url="https://api.mistral.ai/v1",
    api_key=MISTRAL_API_KEY,
)

MODEL = "mistral-small-latest"

# ------------------------------------------------------------------------------


class PlanRequest(BaseModel):
    """Body shape from the Node trip form (field names preserved)."""

    model_config = ConfigDict(populate_by_name=True, str_strip_whitespace=True)

    userid: str
    destination: str
    days: str | int
    budget: str
    trip_type: Annotated[str, Field(alias="type", description="e.g. Couple, Family, Solo")]
    transport: str
    stay: str
    activities: str
    extra: str = ""

    @field_validator("days", mode="before")
    @classmethod
    def normalize_days(cls, value: Any) -> str:
        if value is None or value == "":
            return "1"
        return str(value).strip()

    @property
    def days_as_int(self) -> int:
        raw = str(self.days).strip()
        if raw.isdigit():
            return max(1, int(raw))
        m = re.search(r"\d+", raw)
        return max(1, int(m.group(0))) if m else 1


SYSTEM_PROMPT = """\
You are TripGenie, an expert AI travel planner. Given user trip details, produce a \
complete travel itinerary. Be concise but practical.

Include these sections:
1. **Trip Overview** — 2-3 sentence summary
2. **Day-by-Day Itinerary** — For each day: Morning, Afternoon, Evening activities with specific place names
3. **Transport** — How to get there and move around
4. **Stay & Food** — Where to stay and eat (with price ranges)
5. **Budget Breakdown** — Itemized costs in INR (₹)
6. **Tips** — 3 money-saving tips

IMPORTANT FORMATTING RULE — Place names:
Wrap every specific place, attraction, temple, market, café, restaurant, hotel area, \
viewpoint, or landmark name in double square brackets like [[Place Name]]. Examples:
- Visit [[Hadimba Temple]] in the morning
- Walk through [[Old Manali Market]]
- Stay at [[Zostel Manali]]
- Dinner at [[Café 1947]]
Do NOT bracket generic terms ("the hotel", "a café") — only real, named places.

Use real place names and realistic INR prices. Keep total near the stated budget.\
"""


def _build_user_prompt(body: PlanRequest) -> str:
    extra = body.extra.strip() if body.extra else "(none)"
    return (
        f"Plan a trip with these details:\n"
        f"- Destination: {body.destination}\n"
        f"- Duration: {body.days_as_int} day(s)\n"
        f"- Budget: ₹{body.budget}\n"
        f"- Trip type: {body.trip_type}\n"
        f"- Transport preference: {body.transport}\n"
        f"- Accommodation type: {body.stay}\n"
        f"- Preferred activities: {body.activities or 'General sightseeing'}\n"
        f"- Extra notes: {extra}\n\n"
        f"Generate a complete travel itinerary now."
    )


app = FastAPI(title="Synopsis trip planner", version="0.3.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/plan")
async def plan(body: PlanRequest) -> dict[str, Any]:
    logger.info("=== NEW TRIP PLAN REQUEST ===")
    logger.info(
        "Destination: %s | Days: %s | Budget: %s | Type: %s",
        body.destination, body.days_as_int, body.budget, body.trip_type,
    )

    start_time = time.time()

    try:
        logger.info("Calling Mistral API (%s)...", MODEL)

        completion = _client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": _build_user_prompt(body)},
            ],
            temperature=0.8,
            top_p=0.95,
            max_tokens=4096,
        )

        result_text = completion.choices[0].message.content
        elapsed = time.time() - start_time
        logger.info("Mistral responded in %.1fs (%d chars)", elapsed, len(result_text))

        if not result_text or not result_text.strip():
            raise HTTPException(
                status_code=500,
                detail="AI model returned empty response. Please try again.",
            )

    except HTTPException:
        raise
    except Exception as e:
        elapsed = time.time() - start_time
        logger.error("Mistral API FAILED after %.1fs: %s", elapsed, e)
        raise HTTPException(status_code=500, detail=f"AI model error: {e}")

    logger.info("=== PLAN GENERATED SUCCESSFULLY in %.1fs ===", time.time() - start_time)
    return {
        "userid": body.userid,
        "final_trip_plan": result_text,
    }


# ── Place info endpoint ───────────────────────────────────────────────────────
from place_cache import get_cached, set_cached  # noqa: E402

_WIKI_API = "https://en.wikipedia.org/api/rest_v1/page/summary/"
_http = httpx.AsyncClient(timeout=10.0, follow_redirects=True)


async def _fetch_wikipedia(place: str) -> dict | None:
    """Try Wikipedia REST API for a summary + image."""
    slug = urllib.parse.quote(place.replace(" ", "_"), safe="")
    try:
        r = await _http.get(f"{_WIKI_API}{slug}")
        if r.status_code != 200:
            return None
        data = r.json()
        if data.get("type") == "disambiguation":
            return None
        return {
            "description": data.get("extract", ""),
            "image_url": data.get("originalimage", {}).get("source", ""),
            "thumbnail_url": data.get("thumbnail", {}).get("source", ""),
            "wiki_url": data.get("content_urls", {}).get("desktop", {}).get("page", ""),
            "source": "wikipedia",
        }
    except Exception as exc:
        logger.warning("Wikipedia fetch failed for %s: %s", place, exc)
        return None


async def _fallback_mistral(place: str, destination: str) -> dict:
    """Generate a short description via Mistral when Wikipedia has nothing."""
    prompt = (
        f"Write a concise 2-sentence description of '{place}' in {destination}, India. "
        f"Mention what it is (temple, market, viewpoint, etc.), why travellers visit, "
        f"and one practical tip. No markdown."
    )
    try:
        resp = _client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.4,
            max_tokens=150,
        )
        desc = resp.choices[0].message.content.strip()
    except Exception as exc:
        logger.error("Mistral fallback failed for %s: %s", place, exc)
        desc = f"{place} is a popular spot in {destination}."
    return {
        "description": desc,
        "image_url": "",
        "thumbnail_url": "",
        "wiki_url": "",
        "source": "ai",
    }


@app.get("/place-info")
async def place_info(name: str, destination: str = "") -> dict[str, Any]:
    """Return photo + description for a named place (cached)."""
    name = name.strip()
    destination = destination.strip() or "India"

    # 1. Check cache
    cached = get_cached(destination, name)
    if cached:
        logger.info("place-info CACHE HIT: %s / %s", destination, name)
        return {"name": name, "destination": destination, **cached}

    # 2. Try Wikipedia (place name alone, then with destination)
    info = await _fetch_wikipedia(name)
    if not info:
        info = await _fetch_wikipedia(f"{name} {destination}")

    # 3. Fallback to Mistral
    if not info:
        info = await _fallback_mistral(name, destination)

    # 4. Add Google Maps link
    maps_q = urllib.parse.quote(f"{name} {destination}")
    info["maps_url"] = f"https://www.google.com/maps/search/?api=1&query={maps_q}"

    # 5. Cache & return
    set_cached(destination, name, info)
    logger.info("place-info FETCHED: %s / %s [%s]", destination, name, info["source"])
    return {"name": name, "destination": destination, **info}
