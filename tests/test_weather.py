import httpx
from backend import weather
from tests.test_workflow import c, login

def test_weather_cache_validation_and_failure(monkeypatch):
    weather.cache.clear()
    h,_ = login('天气体验')
    calls=[]
    class Client:
        def __init__(self,**kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self,*args): pass
        async def get(self,url,params):
            calls.append(params)
            return httpx.Response(200,request=httpx.Request('GET',url),json={'current':{'temperature_2m':9.2,'weather_code':3,'is_day':1,'time':'2026-12-09T16:30'}})
    monkeypatch.setattr(weather.httpx,'AsyncClient',Client)
    coords={'latitude':31.23456,'longitude':121.51234}
    assert c.post('/api/weather/current',json=coords).status_code==401
    assert c.post('/api/weather/current',headers=h,json={'latitude':91,'longitude':0}).status_code==422
    for _ in range(2):
        result=c.post('/api/weather/current',headers=h,json=coords)
        assert result.status_code==200
        assert result.json()['temperature']==9
    assert len(calls)==1
    assert calls[0]['latitude']==31.23 and calls[0]['longitude']==121.51
    assert 'latitude' not in result.json()
    weather.cache.clear()
    async def unavailable(self,*args,**kwargs): raise httpx.ConnectTimeout('offline')
    monkeypatch.setattr(Client,'get',unavailable)
    assert c.post('/api/weather/current',headers=h,json=coords).status_code==503
    assert not weather.cache
