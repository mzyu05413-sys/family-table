"""Nearby weather; rounded coordinates are cached in memory, never persisted."""
import asyncio
import math
import os
import time
import threading
from collections import OrderedDict

import httpx
from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, Field


class Location(BaseModel):
    city: str = Field(default="", max_length=60)
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)


cache = OrderedDict()
city_cache = OrderedDict()
city_gate = threading.Lock()
next_city_request_at = 0.0


def city_name(payload):
    """Use an administrative name, never the nearest shop/street name."""
    features = payload.get('features', [])
    if not features:
        return ''
    address = features[0].get('properties', {})
    state = address.get('state', '')
    if state in ('北京市', '上海市', '天津市', '重庆市'):
        return state
    value = address.get('city') or address.get('county') or ''
    return value.strip()[:60] if isinstance(value, str) else ''


async def nearby_city(client, key):
    """Occasional, cached Photon lookups. Failure must not hide the weather."""
    global next_city_request_at
    endpoint = os.environ.get('CITY_GEOCODER_URL', 'https://photon.komoot.io/reverse').strip()
    if not endpoint:
        return ''
    now = time.monotonic()
    with city_gate:
        cached = city_cache.get((endpoint, key))
        if cached and now < cached[0]:
            city_cache.move_to_end((endpoint, key))
            return cached[1]
        # Single-worker family deployment: at most one outgoing lookup per second.
        if now < next_city_request_at:
            return ''
        next_city_request_at = now + 1.1
    city = ''
    try:
        response = await asyncio.wait_for(client.get(
            endpoint, params={'lat': key[0], 'lon': key[1], 'limit': 1},
            headers={'User-Agent': 'FamilyTable/3.0 (+https://github.com/mzyu05413-sys/family-table)'},
            timeout=10,
        ), timeout=10)
        response.raise_for_status()
        city = city_name(response.json())
    except (asyncio.TimeoutError, httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        pass
    with city_gate:
        city_cache[(endpoint, key)] = (time.monotonic() + (86400 if city else 300), city)
        city_cache.move_to_end((endpoint, key))
        while len(city_cache) > 256:
            city_cache.popitem(last=False)
    return city


def register_weather(app, user):
    @app.get('/api/weather/cities')
    async def search_cities(q: str = Query(min_length=2, max_length=40), account=Depends(user)):
        try:
            async with httpx.AsyncClient(timeout=6) as client:
                response = await client.get('https://geocoding-api.open-meteo.com/v1/search',
                    params={'name':q.strip(), 'count':10, 'language':'zh', 'format':'json'})
                response.raise_for_status()
                return [dict(name=r['name'], region=' · '.join(filter(None,[r.get('country'),r.get('admin1'),r.get('admin2')])),
                             latitude=r['latitude'], longitude=r['longitude'])
                        for r in response.json().get('results',[]) if str(r.get('feature_code','')).startswith('PPL')][:6]
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            raise HTTPException(503, '城市暂时没查到，请稍后重试')

    @app.post('/api/weather/current')
    async def current_weather(location: Location, account=Depends(user)):
        key = (round(location.latitude, 2), round(location.longitude, 2), location.city)
        cached = cache.get(key)
        if cached and time.monotonic() - cached[0] < 600:
            cache.move_to_end(key)
            return cached[1]
        try:
            async with httpx.AsyncClient(timeout=6) as client:
                # Look up both concurrently so a slow city service does not add
                # its full timeout to the weather request's latency.
                response, city = await asyncio.gather(
                    client.get('https://api.open-meteo.com/v1/forecast', params={
                        'latitude': key[0], 'longitude': key[1],
                        'current': 'temperature_2m,weather_code,is_day', 'timezone': 'auto',
                    }),
                    asyncio.sleep(0, result=location.city) if location.city else nearby_city(client, key),
                )
                response.raise_for_status()
                current = response.json()['current']
                temperature = float(current['temperature_2m'])
                if not math.isfinite(temperature):
                    raise ValueError('Invalid temperature')
                result = {'temperature': round(temperature), 'code': int(current['weather_code']),
                          'is_day': bool(current['is_day']), 'observed_at': str(current['time']),
                          'source': 'Open-Meteo'}
                result['city'] = city
                result['location_source'] = '手动选择城市' if location.city else ('Photon / OpenStreetMap' if result['city'] else '')
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            raise HTTPException(503, '天气暂时没取到，稍后点一下重试')
        cache[key] = (time.monotonic(), result)
        cache.move_to_end(key)
        while len(cache) > 128:
            cache.popitem(last=False)
        return result
