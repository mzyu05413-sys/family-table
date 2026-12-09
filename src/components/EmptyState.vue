<script setup lang="ts">
defineProps<{ icon?: string; title: string; description?: string }>();
</script>
<template>
  <view class="empty"
    ><text class="empty-icon">{{ icon || "🍃" }}</text
    ><text class="empty-title">{{ title }}</text
    ><text class="muted">{{ description }}</text
    ><slot
  /></view>
</template>
