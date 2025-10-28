

# 1) Install dependencies (run once)
!pip -q install requests feedparser

# 2) Imports
import requests
import feedparser
import json
import re
from datetime import datetime
from IPython.display import display, Markdown

# ---- Configuration ----
.
NEWSAPI_KEY = None

# ---- Helper utilities ----

def print_md(s):
    display(Markdown(s))

def safe_get(url, params=None, timeout=10, headers=None):
    """HTTP GET with basic error handling, returns (ok, data_or_error)"""
    try:
        r = requests.get(url, params=params, timeout=timeout, headers=headers)
        r.raise_for_status()
        return True, r
    except requests.RequestException as e:
        return False, str(e)

# ---- Geocoding (Open-Meteo geocoding, no key) ----

def geocode_place(place_name):
    """
    Uses open-meteo geocoding API to get lat/lon for a place name.
    Returns dict with 'name','latitude','longitude','country' or raises ValueError.
    """
    place_name = place_name.strip()
    if not place_name:
        raise ValueError("Empty place name for geocoding.")
    url = "https://geocoding-api.open-meteo.com/v1/search"
    ok, resp = safe_get(url, params={"name": place_name, "count": 5})
    if not ok:
        raise ValueError(f"Geocoding request failed: {resp}")
    data = resp.json()
    if not data.get("results"):
        raise ValueError(f"No geocoding results for '{place_name}'.")
    # Return the top result
    top = data["results"][0]
    return {
        "name": top.get("name"),
        "latitude": top.get("latitude"),
        "longitude": top.get("longitude"),
        "country": top.get("country"),
        "timezone": top.get("timezone")
    }

# ---- Weather (Open-Meteo) ----

def get_weather_for_place(place_name):
    """
    Get a simple, human-friendly weather summary for a place using Open-Meteo.
    No API key required.
    """
    try:
        geo = geocode_place(place_name)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    lat = geo['latitude']
    lon = geo['longitude']
    # Request current weather and hourly forecast snippet
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "current_weather": True,
        "hourly": "temperature_2m,relativehumidity_2m,precipitation",
        "timezone": geo.get("timezone") or "UTC"
    }
    ok, resp = safe_get(url, params=params)
    if not ok:
        return {"ok": False, "error": resp}
    data = resp.json()
    cw = data.get("current_weather")
    if not cw:
        return {"ok": False, "error": "No current weather available."}
    # Format a friendly summary
    temp = cw.get("temperature")
    wind = cw.get("windspeed")
    wind_dir = cw.get("winddirection")
    time_iso = cw.get("time")
    summary = f"Weather for **{geo['name']}, {geo['country']}** (as of {time_iso} {geo.get('timezone','UTC')}):\n\n"
    summary += f"- Temperature: **{temp}°C**\n"
    summary += f"- Wind: **{wind} km/h** (direction {wind_dir}°)\n"
    # Try to add hourly precipitation/humidity for the next few hours if present
    hourly = data.get("hourly")
    if hourly:
        temps = hourly.get("temperature_2m", [])
        hums = hourly.get("relativehumidity_2m", [])
        precs = hourly.get("precipitation", [])
        # Show next 6 hours if available
        show_hours = min(6, len(temps))
        if show_hours > 0:
            summary += "\n**Next hours (approx):**\n"
            now_idx = 0
            times = hourly.get("time", [])
            for i in range(show_hours):
                t = times[i] if i < len(times) else "N/A"
                tt = temps[i] if i < len(temps) else "N/A"
                rr = hums[i] if i < len(hums) else "N/A"
                pr = precs[i] if i < len(precs) else "N/A"
                summary += f"- {t}: {tt}°C, humidity {rr}%, precip {pr} mm\n"
    return {"ok": True, "text": summary}

# ---- Dictionary (Free API) ----

def define_word(word):
    """
    Use dictionaryapi.dev to fetch definitions for a word.
    """
    word = word.strip().lower()
    if not word:
        return {"ok": False, "error": "Empty word."}
    url = f"https://api.dictionaryapi.dev/api/v2/entries/en/{word}"
    ok, resp = safe_get(url)
    if not ok:
        return {"ok": False, "error": resp}
    try:
        data = resp.json()
    except ValueError:
        return {"ok": False, "error": "Invalid JSON from dictionary API."}
    if isinstance(data, dict) and data.get("title"):
        # API returns an error object
        return {"ok": False, "error": data.get("message", str(data))}
    # Build a readable definition string
    out = f"**Definitions for '{word}':**\n\n"
    displayed = 0
    for entry in data:
        word_text = entry.get("word")
        phonetics = entry.get("phonetic") or ""
        if phonetics:
            out += f"- Pronunciation: `{phonetics}`\n\n"
        meanings = entry.get("meanings", [])
        for meaning in meanings:
            part_of_speech = meaning.get("partOfSpeech")
            defs = meaning.get("definitions", [])
            out += f"**{part_of_speech}**\n"
            for d in defs[:3]:  # show up to 3 definitions per meaning
                definition = d.get("definition")
                example = d.get("example")
                out += f"- {definition}\n"
                if example:
                    out += f"  - _Example_: {example}\n"
            out += "\n"
        displayed += 1
        if displayed >= 2:
            break
    return {"ok": True, "text": out}

# ---- News ----

def news_via_newsapi(query, api_key, page_size=5):
    """
    Use NewsAPI (requires a key). Returns top headlines/articles for the query.
    """
    if not api_key:
        return {"ok": False, "error": "No NewsAPI key provided."}
    url = "https://newsapi.org/v2/everything"
    params = {
        "q": query,
        "pageSize": page_size,
        "sortBy": "publishedAt",
        "language": "en"
    }
    headers = {"Authorization": api_key}
    ok, resp = safe_get(url, params=params, headers=headers)
    if not ok:
        return {"ok": False, "error": resp}
    data = resp.json()
    if data.get("status") != "ok":
        return {"ok": False, "error": data}
    articles = data.get("articles", [])
    if not articles:
        return {"ok": False, "error": "No articles found."}
    out = f"**News for '{query}' (source: NewsAPI)**\n\n"
    for a in articles:
        title = a.get("title")
        src = a.get("source", {}).get("name")
        url_ = a.get("url")
        published = a.get("publishedAt")
        out += f"- **{title}** — {src} ({published})\n  - {url_}\n"
    return {"ok": True, "text": out}

def news_via_rss(query, max_items=5):
    """
    Use Google News RSS as a no-key fallback.
    Query is inserted into the RSS search URL.
    """
    q_encoded = requests.utils.requote_uri(query)
    url = f"https://news.google.com/rss/search?q={q_encoded}&hl=en-US&gl=US&ceid=US:en"
    ok, resp = safe_get(url)
    if not ok:
        return {"ok": False, "error": resp}
    feed = feedparser.parse(resp.content)
    if not feed.entries:
        return {"ok": False, "error": "No RSS items found."}
    out = f"**News for '{query}' (source: Google News RSS fallback)**\n\n"
    for e in feed.entries[:max_items]:
        title = e.get("title")
        link = e.get("link")
        published = e.get("published", "")
        out += f"- **{title}** ({published})\n  - {link}\n"
    return {"ok": True, "text": out}

# ---- Simple intent detection / tool selection ----

def extract_location_from_text(text):
    """
    Very simple heuristic: look for 'in <location>' or 'at <location>'.
    If found, return the location string; otherwise None.
    """
    text = text.strip()
    # common pattern: "weather in Chennai" OR "what's the weather in Chennai?"
    m = re.search(r'\b(?:in|at|for)\s+([A-Za-z\s,]+?)(?:\?|$)', text, re.IGNORECASE)
    if m:
        loc = m.group(1).strip()
        # trim trailing words like 'today' if included
        loc = re.sub(r'\b(today|now|tomorrow|tonight)\b', '', loc, flags=re.IGNORECASE).strip()
        # remove trailing punctuation
        loc = loc.rstrip(' .?,!')
        return loc or None
    return None

def choose_tool_and_params(user_text):
    """
    Decide which tool to call and parameters.
    Returns dict: {'tool': 'weather'|'news'|'define'|'unknown', 'param': ...}
    """
    t = user_text.lower()
    # prioritize exact keywords
    if 'define ' in t or t.startswith('define') or 'meaning of' in t or 'what does' in t and 'mean' in t:
        # try to extract word
        # patterns like "define serendipity" or "meaning of serendipity"
        m = re.search(r'(?:define|meaning of)\s+([A-Za-z\-]+)', user_text, re.IGNORECASE)
        if m:
            return {"tool": "define", "param": m.group(1)}
        # fallback: use last word
        return {"tool": "define", "param": user_text.split()[-1]}
    # weather heuristics
    weather_keywords = ['weather', 'temperature', 'rain', 'forecast', 'hot', 'cold']
    if any(k in t for k in weather_keywords):
        loc = extract_location_from_text(user_text)
        return {"tool": "weather", "param": loc or "your location"}
    # news heuristics
    news_keywords = ['news', 'headlines', 'latest', 'update on', 'what happened']
    if any(k in t for k in news_keywords):
        # use the subject after 'about' or whole sentence
        m = re.search(r'news (?:about|on)?\s*(.+)', user_text, re.IGNORECASE)
        if m:
            query = m.group(1).strip()
        else:
            # try 'about <topic>'
            m2 = re.search(r'about\s+(.+)', user_text, re.IGNORECASE)
            query = m2.group(1).strip() if m2 else user_text
        return {"tool": "news", "param": query}
    # fallback: if user mentions a place + time might be weather
    if 'today' in t or 'tomorrow' in t:
        loc = extract_location_from_text(user_text)
        if loc:
            return {"tool": "weather", "param": loc}
    # final fallback: unknown
    return {"tool": "unknown", "param": user_text}

# ---- Agent runner ----

def run_agent(user_text, newsapi_key=None):
    choice = choose_tool_and_params(user_text)
    tool = choice['tool']
    param = choice['param']
    if tool == 'weather':
        if param == "your location":
            # Ask user for a location (since we can't access device location here)
            return {"ok": False, "text": "I couldn't find a location in your question. Please ask like: 'What's the weather in Chennai?'"}
        out = get_weather_for_place(param)
        if not out.get("ok"):
            return {"ok": False, "text": f"Weather lookup failed: {out.get('error')}"}
        return {"ok": True, "text": out["text"]}
    elif tool == 'news':
        q = param or "latest"
        # prefer NewsAPI if key provided
        if newsapi_key:
            out = news_via_newsapi(q, newsapi_key)
            if out.get("ok"):
                return {"ok": True, "text": out["text"]}
            # if NewsAPI fails, fallback to RSS
            fallback = news_via_rss(q)
            if fallback.get("ok"):
                return {"ok": True, "text": fallback["text"] + f"\n\n(Note: NewsAPI failed: {out.get('error')})"}
            return {"ok": False, "text": f"News lookup failed (NewsAPI & RSS): {out.get('error')}; {fallback.get('error')}"}
        else:
            out = news_via_rss(q)
            if not out.get("ok"):
                return {"ok": False, "text": f"News lookup via RSS failed: {out.get('error')}"}
            return {"ok": True, "text": out["text"]}
    elif tool == 'define':
        word = param
        out = define_word(word)
        if not out.get("ok"):
            return {"ok": False, "text": f"Dictionary lookup failed: {out.get('error')}"}
        return {"ok": True, "text": out["text"]}
    else:
        # unknown: try both news & dictionary fallback guidance
        return {"ok": False, "text": "Sorry — I couldn't decide which API to call. Try asking clearly like:\n- \"What's the weather in Chennai?\"\n- \"Give me the latest news about Tesla\"\n- \"Define serendipity\""}
    
# ---- Interactive prompt for Colab ----

print_md("## Informational Agent ready — Weather / News / Dictionary\n\nType a natural question (examples below).")
print_md("- `What's the weather in Chennai?`\n- `Give me the latest news about OpenAI`\n- `Define serendipity`")

# Optionally collect NewsAPI key
_news_key_prompt = input("If you have a NewsAPI.org key, paste it now (or press Enter to skip): ").strip()
NEWSAPI_KEY = _news_key_prompt or None

# Loop for user queries (press Ctrl+C or stop cell to exit)
print_md("### Enter queries below. Type `exit` to stop.")
while True:
    try:
        q = input("\nAsk (weather / news / define): ").strip()
        if not q:
            print("Please type something or 'exit'.")
            continue
        if q.lower() in ("exit", "quit", "q"):
            print("Goodbye — agent stopped.")
            break
        result = run_agent(q, newsapi_key=NEWSAPI_KEY)
        if result.get("ok"):
            print_md(result["text"])
        else:
            # friendly error / guidance
            print_md(f"**Error / Guidance:** {result.get('text')}")
    except KeyboardInterrupt:
        print("\nInterrupted — stopping.")
        break
    except Exception as e:
        print_md(f"Unexpected error: {e}")
        break
