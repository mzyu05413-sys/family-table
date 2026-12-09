<script setup lang="ts">
import type { Dish } from "../types";
defineProps<{
  dish: Dish;
  count?: number;
  selected?: boolean;
  match?: number;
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
      ><view class="row between"
        ><text class="vote-count"
          ><text class="heart">♥</text> {{ count || 0 }}人想吃</text
        ><button
          class="vote-btn"
          :class="{ selected }"
          @click.stop="$emit('vote')"
        >
          {{ selected ? "✓ 已想吃" : "想吃" }}
        </button></view
      ></view
    ></view
  >
</template>
