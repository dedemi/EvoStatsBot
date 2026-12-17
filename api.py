import json

import aiohttp

INVALID_TOKEN = "INVALID"


async def get_user_stats(api_token: str):
    timeout = aiohttp.ClientTimeout(total=10)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get("https://evoworld.io/api/stats", params={"key": api_token}) as response:
                if response.status == 429 or response.status >= 500:
                    return False

                text = await response.text()
                try:
                    stats = json.loads(text)
                except json.JSONDecodeError:
                    if text.strip().lower().rstrip(".") == "invalid key":
                        return INVALID_TOKEN
                    return False

                if isinstance(stats, str) and stats.strip().lower().rstrip(".") == "invalid key":
                    return INVALID_TOKEN
                if not isinstance(stats, dict):
                    return False

                failed = str(stats.get("success")).lower() == "false" or response.status != 200
                if failed:
                    for field in ("msg", "message", "error"):
                        if "invalid key" in str(stats.get(field, "")).lower():
                            return INVALID_TOKEN
                    return False

                stats["level"] = int(stats["level"])
                stats["experience"] = int(stats["experience"])
                return stats
    except (aiohttp.ClientError, TimeoutError, KeyError, TypeError, ValueError) as error:
        print(f"EvoWorld API request failed ({type(error).__name__})")
        return False
