<script setup lang="ts">
import type { Dish } from "../types";
defineProps<{
  dish: Dish;
  count?: number;
  selected?: boolean;
  match?: number;
  mealLabel?: string;
}>();
defineEmits<{ open: []; vote: [] }>();
</script>
<template>
  <view class="dish-card" @click="$emit('open')"
    ><view class="food-wrap"
      ><image class="food-image" :src="dish.image" mode="aspectFill" /><text
        v-if="match !== undefined"
        class="match-badge"
        >{{ match }}% 食材满足</text
      ><text v-else class="time-badge">◷ {{ dish.cook_time }}分钟</text></view
    ><view class="dish-body"
      ><text class="dish-name">{{ dish.name }}</text
      ><text class="muted tiny dish-taste">{{ dish.taste }}</text
      ><view class="row between meal-vote-actions"
        ><text class="vote-count"
          >{{ mealLabel ? `${mealLabel} · ${count || 0}票` : '点菜前先选餐次' }}</text
        ><button
          class="vote-btn"
          :class="{ selected }"
          @click.stop="$emit('vote')"
        >
          {{ mealLabel ? (selected ? '撤回本餐' : '点这道菜') : '选择餐次' }}
        </button></view
      ></view
    ></view
  >
</template>
