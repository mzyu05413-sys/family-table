<script setup lang="ts">
export type IconName =
  | "home"
  | "book"
  | "fridge"
  | "history"
  | "people"
  | "person"
  | "sun"
  | "moon";
withDefaults(defineProps<{ name: IconName; size?: number }>(), { size: 24 });
</script>
<template>
  <view
    class="app-icon"
    :class="`icon-${name}`"
    :style="{ width: `${size}px`, height: `${size}px` }"
    aria-hidden="true"
  >
    <view class="shape shape-a" /><view class="shape shape-b" /><view
      class="shape shape-c"
    />
    <view v-if="name === 'people' || name === 'sun'" class="shape shape-d" />
  </view>
</template>
<style scoped>
.app-icon {
  position: relative;
  display: inline-block;
  flex-shrink: 0;
  color: inherit;
  vertical-align: middle;
}
.shape {
  position: absolute;
  border-color: currentColor;
  box-sizing: border-box;
}
.icon-home .shape-a {
  width: 55%;
  height: 55%;
  top: 12%;
  left: 23%;
  border-top: 1.8px solid;
  border-left: 1.8px solid;
  border-radius: 3px 0 0;
  transform: rotate(45deg);
}
.icon-home .shape-b {
  width: 62%;
  height: 48%;
  left: 19%;
  top: 42%;
  border: 1.8px solid;
  border-top: 0;
  border-radius: 0 0 3px 3px;
}
.icon-home .shape-c {
  width: 19%;
  height: 30%;
  bottom: 10%;
  left: 41%;
  border: 1.8px solid;
  border-bottom: 0;
  border-radius: 2px 2px 0 0;
}
.icon-book .shape-a,
.icon-book .shape-b {
  width: 40%;
  height: 70%;
  top: 16%;
  border: 1.8px solid;
  border-radius: 3px 4px 1px 2px;
}
.icon-book .shape-a {
  left: 10%;
  transform: skewY(8deg);
}
.icon-book .shape-b {
  right: 10%;
  transform: skewY(-8deg);
}
.icon-book .shape-c {
  height: 57%;
  top: 20%;
  left: 50%;
  border-left: 1.4px solid;
}
.icon-fridge .shape-a {
  inset: 8% 20%;
  border: 1.8px solid;
  border-radius: 4px;
}
.icon-fridge .shape-b {
  left: 20%;
  right: 20%;
  top: 43%;
  border-top: 1.8px solid;
}
.icon-fridge .shape-c {
  width: 2px;
  height: 12%;
  left: 31%;
  top: 26%;
  background: currentColor;
  border-radius: 2px;
  box-shadow: 0 8px 0 currentColor;
}
.icon-history .shape-a {
  inset: 9%;
  border: 1.8px solid;
  border-radius: 50%;
}
.icon-history .shape-b {
  height: 29%;
  top: 23%;
  left: 48%;
  border-left: 1.8px solid;
  border-radius: 2px;
}
.icon-history .shape-c {
  width: 25%;
  top: 49%;
  left: 48%;
  border-top: 1.8px solid;
  transform: rotate(25deg);
  transform-origin: left center;
}
.icon-person .shape-a,
.icon-people .shape-a {
  width: 31%;
  height: 31%;
  left: 35%;
  top: 8%;
  border: 1.8px solid;
  border-radius: 50%;
}
.icon-person .shape-b,
.icon-people .shape-b {
  width: 65%;
  height: 39%;
  left: 18%;
  bottom: 10%;
  border: 1.8px solid;
  border-radius: 50% 50% 4px 4px;
}
.icon-people .shape-a {
  left: 19%;
}
.icon-people .shape-b {
  left: 4%;
  width: 59%;
}
.icon-people .shape-c {
  width: 27%;
  height: 27%;
  right: 8%;
  top: 18%;
  border: 1.8px solid;
  border-radius: 50%;
}
.icon-people .shape-d {
  width: 27%;
  height: 33%;
  right: 0;
  bottom: 10%;
  border: 1.8px solid;
  border-left: 0;
  border-radius: 0 10px 3px 0;
}
.icon-sun .shape-a {
  inset: 28%;
  border: 1.8px solid;
  border-radius: 50%;
}
.icon-sun .shape-b {
  width: 2px;
  height: 13%;
  left: 46%;
  top: 3%;
  background: currentColor;
  box-shadow: 0 18px 0 currentColor;
}
.icon-sun .shape-c {
  height: 2px;
  width: 13%;
  left: 3%;
  top: 46%;
  background: currentColor;
  box-shadow: 18px 0 0 currentColor;
}
.icon-sun .shape-d {
  inset: 10%;
  border: 1.8px dotted;
  border-radius: 50%;
}
.icon-moon .shape-a {
  inset: 10%;
  border: 1.8px solid;
  border-radius: 50%;
}
.icon-moon .shape-b {
  width: 60%;
  height: 60%;
  top: 1%;
  right: 0;
  border-radius: 50%;
  background: var(--icon-surface, #f2eef8);
  border-left: 1.8px solid;
  border-bottom: 1.8px solid;
  transform: rotate(20deg);
}
</style>
