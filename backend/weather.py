"""Nearby weather; rounded coordinates are cached in memory, never persisted."""
import math
import time
from collections import OrderedDict

import httpx
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field


class Location(BaseModel):
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)


cache = OrderedDict()


def register_weather(app, user):
    @app.post('/api/weather/current')
    async def current_weather(location: Location, account=Depends(user)):
        key = (round(location.latitude, 2), round(location.longitude, 2))
        cached = cache.get(key)
        if cached and time.monotonic() - cached[0] < 600:
            cache.move_to_end(key)
            return cached[1]
        try:
            async with httpx.AsyncClient(timeout=6) as client:
                response = await client.get('https://api.open-meteo.com/v1/forecast', params={
                    'latitude': key[0], 'longitude': key[1],
                    'current': 'temperature_2m,weather_code,is_day', 'timezone': 'auto',
                })
                response.raise_for_status()
                current = response.json()['current']
                temperature = float(current['temperature_2m'])
                if not math.isfinite(temperature):
                    raise ValueError('Invalid temperature')
                result = {'temperature': round(temperature), 'code': int(current['weather_code']),
                          'is_day': bool(current['is_day']), 'observed_at': str(current['time']),
                          'source': 'Open-Meteo'}
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            raise HTTPException(503, '天气暂时没取到，稍后点一下重试')
        cache[key] = (time.monotonic(), result)
        cache.move_to_end(key)
        while len(cache) > 128:
            cache.popitem(last=False)
        return result
