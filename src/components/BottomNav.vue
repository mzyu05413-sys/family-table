<script setup lang="ts">
defineProps<{ modelValue: string }>();
defineEmits<{ "update:modelValue": [value: string] }>();
const tabs = [
  ["home", "⌂", "首页"],
  ["menu", "▤", "菜谱"],
  ["fridge", "▣", "冰箱"],
  ["history", "♡", "点餐历史"],
  ["profile", "♙", "我的"],
];
</script>
<template>
  <view class="bottom-nav"
    ><view
      v-for="t in tabs"
      :key="t[0]"
      class="nav-item"
      :class="{ active: modelValue === t[0] }"
      @click="$emit('update:modelValue', t[0])"
      ><text class="nav-icon">{{ t[1] }}</text
      ><text>{{ t[2] }}</text
      ><view class="nav-dot" /></view
  ></view>
</template>
