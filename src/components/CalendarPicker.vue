<script setup lang="ts">
import { computed, ref, watch } from "vue";

const props = defineProps<{ modelValue: string; min?: string }>();
const emit = defineEmits<{ select: [value: string] }>();
const parse = (value: string) => {
  const [year, month, day] = value.split("-").map(Number);
  return new Date(year, month - 1, day);
};
const format = (date: Date) =>
  `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
const cursor = ref(parse(props.modelValue || format(new Date())));
watch(
  () => props.modelValue,
  (value) => value && (cursor.value = parse(value)),
);
const title = computed(
  () => `${cursor.value.getFullYear()} 年 ${cursor.value.getMonth() + 1} 月`,
);
const days = computed(() => {
  const year = cursor.value.getFullYear();
  const month = cursor.value.getMonth();
  const first = new Date(year, month, 1);
  const start = new Date(year, month, 1 - first.getDay());
  return Array.from({ length: 42 }, (_, index) => {
    const date = new Date(start);
    date.setDate(start.getDate() + index);
    const value = format(date);
    return {
      value,
      label: date.getDate(),
      current: date.getMonth() === month,
      selected: value === props.modelValue,
      today: value === format(new Date()),
      disabled: Boolean(props.min && value < props.min),
    };
  });
});
function move(months: number) {
  cursor.value = new Date(
    cursor.value.getFullYear(),
    cursor.value.getMonth() + months,
    1,
  );
}
function shortcut(offset: number) {
  const d = new Date();
  d.setDate(d.getDate() + offset);
  emit("select", format(d));
}
</script>

<template>
  <view class="calendar-card">
    <view class="calendar-heading">
      <button class="calendar-arrow" @click="move(-1)">‹</button>
      <text>{{ title }}</text>
      <button class="calendar-arrow" @click="move(1)">›</button>
    </view>
    <view class="calendar-week">
      <text
        v-for="label in ['日', '一', '二', '三', '四', '五', '六']"
        :key="label"
        >{{ label }}</text
      >
    </view>
    <view class="calendar-grid">
      <view
        v-for="day in days"
        :key="day.value"
        class="calendar-day"
        :class="{
          muted: !day.current,
          selected: day.selected,
          today: day.today,
          disabled: day.disabled,
        }"
        @click="!day.disabled && emit('select', day.value)"
      >
        <text>{{ day.label }}</text
        ><text v-if="day.today" class="calendar-dot" />
      </view>
    </view>
    <view class="calendar-legend"
      ><text>● 今天</text><text>杏色日期为已选择</text></view
    >
    <view class="chip-row"
      ><text class="chip" @click="shortcut(0)">今天</text
      ><text class="chip" @click="shortcut(1)">明天</text
      ><text class="chip" @click="shortcut((6 - new Date().getDay() + 7) % 7)"
        >本周六</text
      ></view
    >
  </view>
</template>
