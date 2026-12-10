import httpx
from backend import weather
from tests.test_workflow import c, login


def clear_weather():
    weather.cache.clear()
    weather.city_cache.clear()
    weather.next_city_request_at = 0


def fake_response(url, payload):
    return httpx.Response(200, request=httpx.Request('GET', url), json=payload)


def test_weather_cache_validation_and_failure(monkeypatch):
    clear_weather()
    h, _ = login('天气体验')
    calls = []
    class Client:
        def __init__(self, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def get(self, url, params, **kwargs):
            calls.append((url, params))
            if 'reverse' in url:
                return fake_response(url, {'features': [{'properties': {'city': '黄浦区', 'state': '上海市', 'name': '附近商店'}}]})
            return fake_response(url, {'current': {'temperature_2m': 9.2, 'weather_code': 3, 'is_day': 1, 'time': '2026-12-09T16:30'}})
    monkeypatch.setattr(weather.httpx, 'AsyncClient', Client)
    coords = {'latitude': 31.23456, 'longitude': 121.51234}
    assert c.post('/api/weather/current', json=coords).status_code == 401
    assert c.post('/api/weather/current', headers=h, json={'latitude': 91, 'longitude': 0}).status_code == 422
    for _ in range(2):
        result = c.post('/api/weather/current', headers=h, json=coords)
        assert result.status_code == 200
        assert result.json()['temperature'] == 9
        assert result.json()['city'] == '上海市'
        assert result.json()['location_source'] == 'Photon / OpenStreetMap'
    assert len(calls) == 2
    assert calls[0][1]['latitude'] == 31.23 and calls[0][1]['longitude'] == 121.51
    assert calls[1][1]['lat'] == 31.23 and calls[1][1]['lon'] == 121.51
    assert 'latitude' not in result.json()
    # Weather refreshes after ten minutes; city reuses its longer-lived cache.
    weather.cache.clear()
    assert c.post('/api/weather/current', headers=h, json=coords).json()['city'] == '上海市'
    assert len(calls) == 3
    clear_weather()
    async def unavailable(self, *args, **kwargs): raise httpx.ConnectTimeout('offline')
    monkeypatch.setattr(Client, 'get', unavailable)
    assert c.post('/api/weather/current', headers=h, json=coords).status_code == 503
    assert not weather.cache


def test_city_failure_does_not_remove_weather_and_respects_rate_gate(monkeypatch):
    clear_weather()
    h, _ = login('城市降级')
    reverse_calls = []
    class Client:
        def __init__(self, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def get(self, url, params, **kwargs):
            if 'reverse' in url:
                reverse_calls.append(params)
                raise httpx.ConnectTimeout('city service offline')
            return fake_response(url, {'current': {'temperature_2m': 18, 'weather_code': 0, 'is_day': 1, 'time': '2026-12-09T12:00'}})
    monkeypatch.setattr(weather.httpx, 'AsyncClient', Client)
    monkeypatch.setattr(weather.time, 'monotonic', lambda: 1000)
    r = c.post('/api/weather/current', headers=h, json={'latitude': 30.27, 'longitude': 120.16})
    assert r.status_code == 200 and r.json()['temperature'] == 18 and r.json()['city'] == ''
    weather.cache.clear()
    c.post('/api/weather/current', headers=h, json={'latitude': 30.27, 'longitude': 120.16})
    c.post('/api/weather/current', headers=h, json={'latitude': 30.28, 'longitude': 120.16})
    assert len(reverse_calls) == 1
    clear_weather()
    monkeypatch.setenv('CITY_GEOCODER_URL', '')
    assert c.post('/api/weather/current', headers=h, json={'latitude': 30.27, 'longitude': 120.16}).json()['city'] == ''
    assert len(reverse_calls) == 1
    assert weather.city_name({'features': [{'properties': {'city': '杭州市', 'state': '浙江省', 'name': '楼宇名称'}}]}) == '杭州市'
    assert weather.city_name({'features': [{'properties': {'name': '某商店', 'state': '浙江省'}}]}) == ''
    assert weather.city_name({'features': []}) == ''


def test_manual_city_weather_does_not_require_reverse_lookup(monkeypatch):
    clear_weather()
    h,_=login('手选城市')
    calls=[]
    class Client:
        def __init__(self,**kwargs):pass
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        async def get(self,url,params,**kwargs):
            calls.append(url)
            if 'geocoding-api' in url:
                return fake_response(url,{'results':[{'name':'杭州','country':'中国','admin1':'浙江','feature_code':'PPLA','latitude':30.29,'longitude':120.16},{'name':'机场','feature_code':'AIRP'}]})
            assert 'reverse' not in url
            return fake_response(url,{'current':{'temperature_2m':12,'weather_code':3,'is_day':1,'time':'2026-12-10T12:00'}})
    monkeypatch.setattr(weather.httpx,'AsyncClient',Client)
    assert c.get('/api/weather/cities?q=杭州').status_code==401
    assert c.get('/api/weather/cities?q=a',headers=h).status_code==422
    result=c.get('/api/weather/cities?q=杭州',headers=h).json()
    assert len(result)==1 and result[0]['name']=='杭州'
    r=c.post('/api/weather/current',headers=h,json={'latitude':30.29,'longitude':120.16,'city':'杭州'})
    assert r.status_code==200 and r.json()['city']=='杭州'
    assert r.json()['location_source']=='手动选择城市'
    assert len(calls)==2
    async def offline(self,*args,**kwargs):raise httpx.ConnectTimeout('offline')
    monkeypatch.setattr(Client,'get',offline)
    assert c.get('/api/weather/cities?q=杭州',headers=h).status_code==503
