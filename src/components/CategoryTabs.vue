<script setup lang="ts">
defineProps<{ items: string[]; modelValue: string }>();
defineEmits<{ "update:modelValue": [value: string] }>();
</script>
<template>
  <scroll-view scroll-x class="categories"
    ><view class="category-track"
      ><text
        v-for="item in items"
        :key="item"
        class="category"
        :class="{ active: modelValue === item }"
        @click="$emit('update:modelValue', item)"
        >{{ item }}</text
      ></view
    ></scroll-view
  >
</template>
