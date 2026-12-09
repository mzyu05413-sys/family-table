<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { api } from '../api';
import { useStore } from '../store';
import { canonicalName, usable, available } from '../ingredients';
import type { Dish } from '../types';
import CategoryTabs from './CategoryTabs.vue';
type Recipe = Dish & {steps:string[];emoji?:string};
const s=useStore();
const recipes=ref<Recipe[]>([]), loading=ref(true), error=ref(''), query=ref(''), category=ref('全部'), mode=ref('逛逛菜谱'), selected=ref<string[]>([]), expanded=ref(''), adding=ref('');
const ingredientOptions=computed(()=>[...new Set(recipes.value.flatMap(r=>r.ingredients.map(i=>canonicalName(i.name))))]);
const visible=computed(()=>recipes.value.filter(r=>(category.value==='全部'||r.category===category.value)&&(!query.value.trim()||[r.name,r.taste,...r.ingredients.map(i=>i.name)].join(' ').includes(query.value.trim())||r.ingredients.some(i=>canonicalName(i.name)===canonicalName(query.value.trim())))&&(mode.value!=='食材搭配'||selected.value.every(n=>r.ingredients.some(i=>canonicalName(i.name)===n)))));
const existing=(r:Recipe)=>s.dishes.find(d=>d.name===r.name||(d as Dish & {catalog_id?:string}).catalog_id===r.id);
function toggle(name:string){selected.value=selected.value.includes(name)?selected.value.filter(n=>n!==name):[...selected.value,name];}
function useFridge(){selected.value=[...new Set(s.fridge.filter(usable).map(i=>canonicalName(i.name)))].filter(n=>ingredientOptions.value.includes(n)&&!['食用油','盐','生抽','醋','香油','大蒜','八角','冰糖'].includes(n));}
async function load(){loading.value=true;error.value='';try{recipes.value=await api('/discovery/recipes');}catch(e){error.value=(e as Error).message;}finally{loading.value=false;}}
async function add(r:Recipe){if(adding.value)return;adding.value=r.id;try{const result=await api<{dish:Dish;created:boolean}>(`/discovery/recipes/${r.id}/import`,'POST');if(!s.dishes.some(d=>d.id===result.dish.id))s.dishes.push(result.dish);uni.showToast({title:result.created?'已加入我们的菜谱':'我们家已经有这道菜了',icon:'none'});}catch(e){uni.showToast({title:(e as Error).message,icon:'none'});}finally{adding.value='';}}
function clear(){query.value='';category.value='全部';selected.value=[];}
onMounted(load);
</script>
<template>
  <view class="discovery">
    <view class="discovery-intro"><text class="discovery-eyebrow">给平常的一餐，一点新灵感</text><text class="discovery-title">好食材，遇见好味道</text><text>选几样食材，看看今天能做什么</text></view>
    <CategoryTabs v-model="mode" :items="['逛逛菜谱','食材搭配']" />
    <view v-if="loading" class="discovery-message">正在翻开菜谱…</view>
    <view v-else-if="error" class="discovery-message"><text>{{error}}</text><button class="secondary" @click="load">重新加载</button></view>
    <template v-else>
      <view class="search-box"><text>⌕</text><input v-model="query" placeholder="搜索菜名或食材，如番茄" /></view>
      <view v-if="mode==='食材搭配'" class="ingredient-picker">
        <view class="row between"><text class="card-title">手边有哪些食材？</text><button class="text-button" @click="useFridge">从冰箱选入</button></view>
        <text class="tiny muted">会查找包含全部所选食材的菜；可以取消部分食材试试。</text>
        <view class="ingredient-chips"><button v-for="n in ingredientOptions" :key="n" class="ingredient-chip" :class="{chosen:selected.includes(n)}" @click="toggle(n)">{{n}}</button></view>
        <text class="tiny muted">{{selected.length ? `已选：${selected.join('＋')}` : '还没选食材，先随便逛逛也可以'}}</text>
      </view>
      <CategoryTabs v-model="category" :items="['全部','荤菜','素菜','汤','主食']" />
      <view class="discovery-count"><text>精选 {{visible.length}} 道 · 默认 2 人份</text><button v-if="query||selected.length||category!=='全部'" class="text-button" @click="clear">清空筛选</button></view>
      <view v-for="r in visible" :key="r.id" class="discovery-card">
        <view class="discovery-card-top" @click="expanded=expanded===r.id?'':r.id">
          <view v-if="r.emoji" class="recipe-art">{{r.emoji}}</view><image v-else :src="r.image" mode="aspectFill" class="discovery-photo" />
          <view class="grow"><text class="card-title">{{r.name}}</text><text class="tiny muted">{{r.cook_time}} 分钟 · {{r.category}} · {{r.spicy_level}}</text><text class="discovery-ingredients">{{r.ingredients.map(i=>i.name).join(' · ')}}</text></view>
        </view>
        <view class="discovery-card-actions"><button class="text-button" @click="expanded=expanded===r.id?'':r.id">{{expanded===r.id?'收起做法':'查看食材与做法'}} {{expanded===r.id?'⌃':'⌄'}}</button><button class="recipe-import" :disabled="!!existing(r)||!!adding" @click="add(r)">{{existing(r)?'✓ 已在我家':adding===r.id?'正在加入…':'＋ 加入我家菜谱'}}</button></view>
        <view v-if="expanded===r.id" class="discovery-details">
          <text class="card-title">食材清单 · {{r.servings}} 人份</text>
          <view v-for="i in r.ingredients" :key="i.name" class="discovery-ingredient-row"><text>{{i.name}} {{i.quantity}}{{i.unit}}</text><text class="tiny muted">家里可用 {{available(s.fridge,i)}}{{i.unit}}</text></view>
          <text class="tiny muted">库存按可换算单位核对；用量可在加入后调整。</text>
          <text class="card-title discovery-steps-title">一起动手做</text><text v-for="(step,index) in r.steps" :key="index" class="discovery-step">{{index+1}}. {{step}}</text>
          <text v-if="r.allergens.length" class="discovery-allergens">含：{{r.allergens.join('、')}}；请结合家人口味与忌口调整。</text>
        </view>
      </view>
      <view v-if="!visible.length" class="discovery-message"><text class="card-title">这些食材暂时还没凑成一道菜</text><text>减少几样食材，或换个关键词再找找。</text><button class="secondary" @click="clear">清空筛选</button></view>
      <text class="discovery-footer">先收下喜欢的味道，下次点餐就能选到 ♡</text>
    </template>
  </view>
</template>
<style scoped>
.discovery-intro{padding:24px 20px;border-radius:24px;background:linear-gradient(125deg,#eff5e9,#fff1dc);display:flex;flex-direction:column;gap:9px;color:#7c806c;font-size:13px}.discovery-eyebrow{font-size:11px;letter-spacing:2px;color:#758d65}.discovery-title{font-size:24px;font-weight:700;color:#37583a}.ingredient-picker{background:#fff;padding:16px;border-radius:20px;border:1px solid #e6eadf}.ingredient-chips{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0}.ingredient-chip{margin:0;padding:6px 11px;font-size:12px;line-height:1.5;border-radius:20px;background:#f5f5ed;color:#747a68;letter-spacing:0}.ingredient-chip.chosen{background:#dcebd5;color:#2f6037}.ingredient-chip::after,.recipe-import::after{border:0}.discovery-count{display:flex;align-items:center;justify-content:space-between;color:#91917e;font-size:12px;min-height:40px}.discovery-card{background:#fff;border:1px solid #e8e9df;border-radius:20px;margin-bottom:14px;overflow:hidden}.discovery-card-top{display:flex;align-items:center;gap:14px;padding:14px}.discovery-photo,.recipe-art{width:88px;height:88px;border-radius:14px;flex-shrink:0}.recipe-art{background:#f3f3e5;display:flex;align-items:center;justify-content:center;font-size:38px}.discovery-card-top .grow{min-width:0}.discovery-ingredients{display:block;font-size:11px;line-height:1.7;color:#8b8e7e;margin-top:6px}.discovery-card-actions{display:flex;align-items:center;justify-content:space-between;padding:0 14px 14px;gap:8px}.recipe-import{margin:0;padding:8px 12px;border-radius:16px;background:#e7f0df;color:#3b673f;font-size:12px;line-height:1.5;letter-spacing:0}.recipe-import[disabled]{background:#f1f2eb;color:#8e9585}.discovery-details{border-top:1px dashed #dedfce;margin:0 16px;padding:16px 0}.discovery-ingredient-row{display:flex;justify-content:space-between;gap:8px;font-size:13px;padding:8px 0}.discovery-steps-title{margin-top:20px}.discovery-step{display:block;font-size:13px;line-height:1.9;margin-top:10px;color:#646b5b}.discovery-allergens{display:block;font-size:11px;line-height:1.8;margin-top:15px;color:#99846a}.discovery-message{padding:32px 12px;display:flex;flex-direction:column;gap:18px;text-align:center;color:#818773;font-size:13px}.discovery-footer{display:block;text-align:center;color:#a3a18d;font-size:12px;margin:26px 0}.text-button{font-size:12px}.discovery-card .card-title{font-size:16px}
</style>
