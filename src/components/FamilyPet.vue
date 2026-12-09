<script setup lang="ts">
import { ref, onUnmounted } from 'vue';
const expanded = ref(false);
const sleeping = ref(false);
const reaction = ref('');
const message = ref('喵～今天也要好好吃饭呀。');
const affection = ref(Number(uni.getStorageSync('family-pet-affection')) || 0);
let timer: ReturnType<typeof setTimeout> | undefined;
let lastFed = Number(uni.getStorageSync('family-pet-last-fed')) || 0;
function interact(action: 'pet' | 'feed' | 'sleep') {
  if (timer) clearTimeout(timer);
  if (action === 'feed' && Date.now() - lastFed < 60000) {
    message.value = '肚子圆圆的，陪我玩一会儿吧～';
    reaction.value = '';
    return;
  }
  sleeping.value = action === 'sleep';
  reaction.value = action;
  if (action === 'pet') {
    message.value = ['呼噜呼噜，好舒服～', '蹭蹭你，今天辛苦啦。', '再摸一下嘛，喵～'][affection.value % 3];
  } else if (action === 'feed') {
    lastFed = Date.now();
    uni.setStorageSync('family-pet-last-fed', lastFed);
    message.value = '猫粮香香，谢谢你照顾我！';
  } else message.value = '呼……开饭的时候叫我呀。';
  affection.value += 1;
  uni.setStorageSync('family-pet-affection', affection.value);
  timer = setTimeout(() => { reaction.value = ''; }, 1300);
}
onUnmounted(() => { if (timer) clearTimeout(timer); });
</script>

<template>
  <view class="family-pet">
    <view class="pet-summary" @click="expanded = !expanded">
      <view class="pet-portrait" :class="[reaction, { sleeping }]">
        <image src="/static/pet/family-cat.jpg" mode="aspectFill" />
        <text v-if="sleeping" class="pet-spark">zZ</text>
        <text v-else-if="reaction" class="pet-spark">{{ reaction === 'feed' ? '♡' : '♥' }}</text>
      </view>
      <view class="pet-copy"><text class="pet-title">餐桌小猫 <text class="pet-tag">陪你吃饭</text></text><text class="pet-message">{{ message }}</text></view>
      <text class="pet-expand">{{ expanded ? '收起 ⌃' : '逗逗它 ⌄' }}</text>
    </view>
    <view v-if="expanded" class="pet-playroom">
      <view class="pet-actions"><button @click="interact('pet')">♡ 摸摸头</button><button @click="interact('feed')">◡ 喂猫粮</button><button @click="interact('sleep')">☾ 哄睡觉</button></view>
      <text class="pet-memory">陪伴的小瞬间 · {{ affection }} 次亲密互动</text>
    </view>
  </view>
</template>

<style scoped>
.family-pet { margin: 14px 0 20px; padding: 14px; border: 1px solid #eddfcb; border-radius: 20px; background: linear-gradient(120deg, #fff5e5, #fffdf8); }
.pet-summary { display: flex; align-items: center; gap: 12px; }
.pet-portrait { position: relative; flex-shrink: 0; width: 62px; height: 62px; transform-origin: center bottom; }
.pet-portrait image { width: 62px; height: 62px; border-radius: 50%; border: 3px solid white; box-sizing: border-box; }
.pet-copy { flex: 1; min-width: 0; }
.pet-title { display: block; color: #725039; font-size: 14px; font-weight: 600; }
.pet-tag { margin-left: 5px; font-size: 10px; color: #ad8764; font-weight: 400; }
.pet-message { display: block; margin-top: 6px; font-size: 12px; line-height: 1.6; color: #947963; }
.pet-expand { flex-shrink: 0; color: #977b60; font-size: 10px; }
.pet-actions { display: flex; gap: 8px; margin-top: 16px; }
.pet-actions button { flex: 1; padding: 9px 2px; margin: 0; line-height: 1.5; font-size: 12px; color: #74563c; background: #fff; border-radius: 12px; }
.pet-actions button::after { border: 1px solid #eee3d4; border-radius: 24px; }
.pet-memory { display: block; text-align: center; margin-top: 12px; font-size: 10px; color: #ac9680; }
.pet-spark { position: absolute; right: -3px; top: -5px; color: #d68c79; font-size: 18px; }
.pet-portrait.pet { animation: pet-wiggle .4s ease-in-out 3; }
.pet-portrait.feed { animation: pet-hop .4s ease-in-out 3; }
.pet-portrait.sleeping { animation: pet-breathe 3s ease-in-out infinite; }
@keyframes pet-wiggle { 0%,100% { transform: rotate(0); } 30% { transform: rotate(-9deg); } 70% { transform: rotate(9deg); } }
@keyframes pet-hop { 50% { transform: translateY(-8px); } }
@keyframes pet-breathe { 50% { transform: scale(.96); } }
@media (prefers-reduced-motion: reduce) { .pet-portrait { animation: none !important; } }
</style>
