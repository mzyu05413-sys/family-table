<script setup lang="ts">
import AppIcon, { type IconName } from "./AppIcon.vue";
defineProps<{ modelValue: string }>();
defineEmits<{ "update:modelValue": [value: string] }>();
const tabs: { id: string; icon: IconName; label: string }[] = [
  { id: "home", icon: "home", label: "首页" },
  { id: "menu", icon: "book", label: "菜谱" },
  { id: "fridge", icon: "fridge", label: "冰箱" },
  { id: "history", icon: "history", label: "点餐历史" },
  { id: "profile", icon: "person", label: "我的" },
];
</script>
<template>
  <view class="bottom-nav"
    ><view
      v-for="t in tabs"
      :key="t.id"
      class="nav-item"
      :class="{ active: modelValue === t.id }"
      @click="$emit('update:modelValue', t.id)"
      ><view class="nav-icon"><AppIcon :name="t.icon" :size="23" /></view
      ><text>{{ t.label }}</text
      ><view class="nav-dot" /></view
  ></view>
</template>
