<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { api } from "../api";
type Weather = {
  temperature: number;
  code: number;
  is_day: boolean;
  observed_at: string;
  source: string;
  city?: string;
  location_source?: string;
};
type City = {name:string;region:string;latitude:number;longitude:number};
const selectedCity = ref<City|null>(uni.getStorageSync('weather-selected-city') || null);
let secureLocation = true;
// #ifdef H5
secureLocation = window.isSecureContext;
// #endif
function chooseCity(){
  uni.showModal({title:'选择天气城市',editable:true,placeholderText:'输入城市名，如杭州或 Hangzhou',confirmText:'查找城市',success:async r=>{
    if(!r.confirm)return;
    const q=(r.content||'').trim();
    if(q.length<2){uni.showToast({title:'请输入至少两个字',icon:'none'});return;}
    loading.value=true;
    try{
      const cities=await api<City[]>('/weather/cities?q='+encodeURIComponent(q));
      if(!cities.length){uni.showToast({title:'没找到城市，可以试试拼音',icon:'none'});return;}
      uni.showActionSheet({itemList:cities.map(c=>`${c.name}（${c.region}）`),success:async choice=>{
        selectedCity.value=cities[choice.tapIndex];
        uni.setStorageSync('weather-selected-city',selectedCity.value);
        await refresh();
      }});
    }catch(e){uni.showToast({title:(e as Error).message,icon:'none'});}
    finally{loading.value=false;}
  }});
}
const weather = ref<Weather | null>(null);
const loading = ref(false);
const error = ref("");
const cityLabel = computed(
  () => weather.value?.city?.replace(/市$/, "") || "附近",
);
const description = computed(() => {
  const code = weather.value?.code;
  if (code === 0) return [weather.value?.is_day ? "☀" : "☾", "晴"];
  if (code === 1 || code === 2) return ["⛅", "多云"];
  if (code === 3) return ["☁", "阴"];
  if (code === 45 || code === 48) return ["🌫", "雾"];
  if (code !== undefined && [71, 73, 75, 77, 85, 86].includes(code))
    return ["❄", "雪"];
  if (code !== undefined && [95, 96, 99].includes(code)) return ["⛈", "雷雨"];
  if (
    code !== undefined &&
    [51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82].includes(code)
  )
    return ["🌧", "雨"];
  return ["🌤", "天气"];
});
function locate(): Promise<{ latitude: number; longitude: number }> {
  // #ifdef H5
  if (!window.isSecureContext)
    return Promise.reject(
      new Error("定位需要 HTTPS；也可以在本机预览中使用。"),
    );
  if (!navigator.geolocation)
    return Promise.reject(new Error("当前浏览器不支持定位。"));
  return new Promise((resolve, reject) =>
    navigator.geolocation.getCurrentPosition(
      (p) =>
        resolve({ latitude: p.coords.latitude, longitude: p.coords.longitude }),
      (e) =>
        reject(
          new Error(
            e.code === 1
              ? "未获得定位权限，请在浏览器网站设置中允许定位后重试。"
              : "暂时无法定位，请稍后再试。",
          ),
        ),
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 300000 },
    ),
  );
  // #endif
  // #ifndef H5
  return new Promise((resolve, reject) =>
    uni.getLocation({
      type: "wgs84",
      success: resolve,
      fail: () =>
        reject(new Error("未能获取位置，请检查小程序定位权限后重试。")),
    }),
  );
  // #endif
}
async function refresh(automatic = false) {
  if (loading.value) return;
  loading.value = true;
  error.value = "";
  try {
    const position = selectedCity.value ? {latitude:selectedCity.value.latitude,longitude:selectedCity.value.longitude,city:selectedCity.value.name} : await locate();
    weather.value = await api<Weather>("/weather/current", "POST", position);
    uni.setStorageSync("nearby-weather", {
      weather: weather.value,
      savedAt: Date.now(),
      version: 2,
    });
    uni.setStorageSync("nearby-weather-enabled", true);
  } catch (e) {
    weather.value = null;
    error.value = (e as Error).message;
    uni.removeStorageSync("nearby-weather");
    if (!automatic)
      uni.showToast({ title: error.value, icon: "none", duration: 3500 });
  } finally {
    loading.value = false;
  }
}
function clickWeather() {
  if (!weather.value) {
    if(!secureLocation || error.value) chooseCity(); else refresh();
    return;
  }
  uni.showModal({
    title: weather.value.city
      ? `${weather.value.city} · 附近天气`
      : "当前位置附近天气",
    content: `${description.value[1]} · ${weather.value.temperature}°C\n天气时间：${weather.value.observed_at.replace("T", " ")}\n天气：Open-Meteo（open-meteo.com）\n${selectedCity.value ? "位置：手动选择城市（Open-Meteo / GeoNames），非实时定位。" : weather.value.city ? "位置：Photon / © OpenStreetMap contributors\nopenstreetmap.org/copyright" : "暂未识别到城市，天气仍按定位位置提供。"}`,
    confirmText: selectedCity.value ? "天气设置" : "刷新天气",
    cancelText: "关闭",
    success: (r) => {
      if (r.confirm) {
        if(!selectedCity.value) refresh();
        else uni.showActionSheet({itemList:secureLocation ? ['刷新天气','切换城市','使用当前位置'] : ['刷新天气','切换城市'],success:choice=>{
          if(choice.tapIndex===1)chooseCity();
          else {if(choice.tapIndex===2){selectedCity.value=null;uni.removeStorageSync('weather-selected-city');}refresh();}
        }});
      }
    },
  });
}
onMounted(() => {
  if(!secureLocation && !selectedCity.value) return;
  const saved = uni.getStorageSync("nearby-weather");
  if (
    saved?.weather &&
    typeof saved.savedAt === "number" &&
    Date.now() - saved.savedAt < 600000 &&
    Date.now() >= saved.savedAt
  ) {
    weather.value = saved.weather;
    if (saved.version !== 2 && uni.getStorageSync("nearby-weather-enabled"))
      refresh(true);
  } else if (uni.getStorageSync("nearby-weather-enabled")) refresh(true);
});
</script>
<template>
  <button
    class="weather-badge"
    :class="{ unavailable: !!error }"
    :disabled="loading"
    @click="clickWeather"
  >
    <text v-if="loading">◌ 获取天气…</text>
    <template v-else-if="weather"
      ><text class="weather-city">{{ cityLabel }}</text
      ><text class="weather-divider">·</text
      ><text
        >{{ description[0] }} {{ description[1] }}
        {{ weather.temperature }}°C</text
      ></template
    >
    <text v-else>{{ error ? "天气未获取 · 重试" : !secureLocation ? "☁ 选城市看天气" : "☁ 定位看天气" }}</text>
  </button>
</template>
<style scoped>
.weather-badge {
  display: inline-flex;
  align-items: center;
  margin: 0;
  gap: 5px;
  padding: 7px 10px;
  background: #fffdf6;
  border: 1px solid #e9e3d4;
  border-radius: 20px;
  color: #807050;
  font-size: 12px;
  line-height: 1.5;
  font-weight: 400;
  letter-spacing: 0;
}
.weather-badge::after {
  border: 0;
}
.weather-city {
  max-width: 84px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #4d6450;
  font-weight: 600;
}
.weather-divider {
  color: #c0b8a5;
}
.weather-badge.unavailable {
  color: #978c7c;
}
</style>
