<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { api } from '../api';
type Weather = { temperature:number; code:number; is_day:boolean; observed_at:string; source:string };
const weather = ref<Weather|null>(null);
const loading = ref(false);
const error = ref('');
const description = computed(() => {
  const code = weather.value?.code;
  if (code === 0) return [weather.value?.is_day ? '☀' : '☾', '晴'];
  if (code === 1 || code === 2) return ['⛅', '多云'];
  if (code === 3) return ['☁', '阴'];
  if (code === 45 || code === 48) return ['🌫', '雾'];
  if (code !== undefined && [71,73,75,77,85,86].includes(code)) return ['❄', '雪'];
  if (code !== undefined && [95,96,99].includes(code)) return ['⛈', '雷雨'];
  if (code !== undefined && [51,53,55,56,57,61,63,65,66,67,80,81,82].includes(code)) return ['🌧', '雨'];
  return ['🌤', '天气'];
});
function locate(): Promise<{latitude:number;longitude:number}> {
  // #ifdef H5
  if (!window.isSecureContext) return Promise.reject(new Error('定位需要 HTTPS；也可以在本机预览中使用。'));
  if (!navigator.geolocation) return Promise.reject(new Error('当前浏览器不支持定位。'));
  return new Promise((resolve,reject) => navigator.geolocation.getCurrentPosition(
    p => resolve({latitude:p.coords.latitude,longitude:p.coords.longitude}),
    e => reject(new Error(e.code === 1 ? '未获得定位权限，请在浏览器网站设置中允许定位后重试。' : '暂时无法定位，请稍后再试。')),
    {enableHighAccuracy:false,timeout:10000,maximumAge:300000},
  ));
  // #endif
  // #ifndef H5
  return new Promise((resolve,reject) => uni.getLocation({type:'wgs84',success:resolve,fail:() => reject(new Error('未能获取位置，请检查小程序定位权限后重试。'))}));
  // #endif
}
async function refresh(automatic = false) {
  if (loading.value) return;
  loading.value = true;
  error.value = '';
  try {
    const position = await locate();
    weather.value = await api<Weather>('/weather/current','POST',position);
    uni.setStorageSync('nearby-weather', {weather:weather.value, savedAt:Date.now()});
    uni.setStorageSync('nearby-weather-enabled', true);
  } catch(e) {
    weather.value = null;
    error.value = (e as Error).message;
    uni.removeStorageSync('nearby-weather');
    if (!automatic) uni.showToast({title:error.value,icon:'none',duration:3500});
  } finally { loading.value = false; }
}
function clickWeather() {
  if (!weather.value) { refresh(); return; }
  uni.showModal({title:'当前位置附近天气',content:`${description.value[1]} · ${weather.value.temperature}°C\n天气时间：${weather.value.observed_at.replace('T',' ')}\n来源：Open-Meteo（open-meteo.com）`,confirmText:'刷新天气',cancelText:'关闭',success:r => {if(r.confirm) refresh();}});
}
onMounted(() => {
  const saved = uni.getStorageSync('nearby-weather');
  if (saved?.weather && typeof saved.savedAt === 'number' && Date.now()-saved.savedAt < 600000 && Date.now() >= saved.savedAt) weather.value = saved.weather;
  else if (uni.getStorageSync('nearby-weather-enabled')) refresh(true);
});
</script>
<template>
  <button class="weather-badge" :class="{unavailable:!!error}" :disabled="loading" @click="clickWeather">
    <text v-if="loading">◌ 获取天气…</text>
    <text v-else-if="weather">{{ description[0] }} {{ description[1] }} {{ weather.temperature }}°C</text>
    <text v-else>{{ error ? '天气未获取 · 重试' : '☁ 定位看天气' }}</text>
  </button>
</template>
<style scoped>
.weather-badge { display:inline-flex; align-items:center; margin:0; padding:6px 9px; background:#f1ecdf; border-radius:20px; color:#827254; font-size:11px; line-height:1.5; font-weight:400; letter-spacing:0; }
.weather-badge::after { border:0; }
.weather-badge.unavailable { color:#978c7c; }
</style>
