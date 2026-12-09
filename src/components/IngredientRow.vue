<script setup lang="ts">
import type { Ingredient } from "../types";
defineProps<{ item: Ingredient; stock?: number }>();
</script>
<template>
  <view class="ingredient-row"
    ><text class="ingredient-emoji">{{ item.emoji }}</text
    ><view class="grow"
      ><text>{{ item.name }}</text
      ><text class="muted tiny">
        × {{ item.quantity }}{{ item.unit }}</text
      ></view
    ><text
      v-if="stock !== undefined"
      class="stock-label"
      :class="{ short: stock < item.quantity }"
      >{{
        stock >= item.quantity
          ? "✓ 库存充足"
          : `缺 ${Number((item.quantity - stock).toFixed(2))}${item.unit}`
      }}</text
    ></view
  >
</template>
