<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, nextTick } from "vue";
import { onLoad, onShareAppMessage, onPageScroll } from "@dcloudio/uni-app";
import { api, uploadDishImage } from "../../api";
import { useStore, days, available } from "../../store";
import {batchCounts, usable, expiring, expired, rules} from "../../ingredients";
import type {
  Dish,
  Gathering,
  FridgeItem,
  ShoppingItem,
  Message,
} from "../../types";
import DishCard from "../../components/DishCard.vue";
import FamilyPet from "../../components/FamilyPet.vue";
import WeatherBadge from "../../components/WeatherBadge.vue";
import AppIcon from "../../components/AppIcon.vue";
import RecipeDiscovery from "../../components/RecipeDiscovery.vue";
import {buildInfo} from "../../version";
const serverBuild=ref<{version:string;date:string;commit:string;dirty?:boolean}|null>(null);
async function showAbout(){modal.value="about";try{serverBuild.value=await api("/version");}catch{serverBuild.value=null;}}
import CategoryTabs from "../../components/CategoryTabs.vue";
import BottomNav from "../../components/BottomNav.vue";
import EmptyState from "../../components/EmptyState.vue";
import IngredientRow from "../../components/IngredientRow.vue";
import CalendarPicker from "../../components/CalendarPicker.vue";
const s = useStore(),
  page = ref("home"),
  category = ref("全部"),
  fridgeCategory = ref("全部"),
  search = ref(""),
  offset = ref(0),
  current = ref<Gathering | null>(null),
  dish = ref<Dish | null>(null),
  gTab = ref("菜品"),
  shopTab = ref("待购买"),
  shopping = ref<ShoppingItem[]>([]),
  messages = ref<Message[]>([]),
  message = ref(""),
  finalIds = ref<string[]>([]),
  modal = ref(""),
  editing = ref(""),
  nickname = ref("小满"),
  familyName = ref("我们家"),
  demoSeed = ref(true),
  inviteToken = ref(""),
  inviteKind = ref("gathering"),
  initializing = ref(true),
  bootError = ref(""),
  shareText = ref(""),
  profileNote = ref("");
const shoppingRevision = ref(0);
const finalServings = ref(2);
const finalRevision = ref(0);
const pendingDish = ref<Dish|null>(null);
const stockTarget = ref<'meal'|'supplies'>('meal');
const placements = ref<{name:string; category:string; storage_type:string; needs_choice:boolean}[]>([]);
function setShopping(value:{items:ShoppingItem[];revision?:number}) {
  shopping.value=value.items;shoppingRevision.value=value.revision || 0;
}
async function reloadShopping() {
  if (current.value) setShopping(await api(`/gatherings/${current.value.id}/shopping-list`));
}
async function chooseStock(target:'meal'|'supplies') {
  await s.run(async () => {
    const names=target==='meal'?shopping.value.filter(i=>i.complete&&!i.stocked).map(i=>i.name):supplies.value.filter(i=>i.complete).map(i=>i.name);
    placements.value=await api('/stock-options','POST',{names});
    stockTarget.value=target;
    if(placements.value.some(p=>p.needs_choice)) { modal.value='stockPlacement';return; }
    await executeStock();
  });
}
async function executeStock() {
  if(placements.value.some(p=>!p.category||!p.storage_type)) throw new Error('请选择分类和存放位置');
  const body={placements:placements.value};
  if(stockTarget.value==='meal') setShopping(await api(`/gatherings/${current.value!.id}/stock`,'POST',body));
  else {await api('/supplies/stock','POST',body);supplies.value=await api('/supplies');}
  modal.value='';await s.load();toast('已入库，请补充保质期');
}
const editingGathering = ref("");
const counts = computed(() => batchCounts(s.fridge));
const mealDay = ref(localDate(new Date()));
const mealDays = computed(() => [0, 1].map(offset => {
  const day = new Date(); day.setDate(day.getDate() + offset);
  return { value: localDate(day), label: offset ? '明天' : '今天' };
}));
const dayMeals = (kind: string) => s.gatherings.filter(g => g.date.slice(0,10) === mealDay.value && mealKind(g) === kind && g.status !== 'cancelled').sort((a,b) => a.date.localeCompare(b.date));
const chefName = (g: Gathering) => s.family?.people.find(p => p.id === (g.chef_id || g.creator_id))?.nickname || '本餐主厨';
const responseLabel = (g: Gathering, id: string) => ({submitted:'已提交', skipped:'不参加', pending:'待提交'}[g.responses?.[id] || 'pending']);
const pendingMembers = (g: Gathering) => g.members.filter(id => !g.responses?.[id] || g.responses[id] === 'pending');
const responseProgress = (g: Gathering) => `${g.members.filter(id => g.responses?.[id] === 'submitted').length} 人已提交 · ${g.members.filter(id => g.responses?.[id] === 'skipped').length} 人不参加 · ${pendingMembers(g).length} 人待提交`;
const chefTasks = computed(() => s.gatherings.filter(g => [g.creator_id, g.chef_id].includes(s.user?.id || '') && ['voting','confirmed'].includes(g.status)).sort((a,b) => a.date.localeCompare(b.date)));
const ballotOpen = computed(() => !!current.value && current.value.status === 'voting' && new Date((current.value.order_deadline || current.value.date).replace(' ','T')).getTime() > Date.now());
async function respondMeal(status: 'submitted' | 'skipped' | 'pending') {
  await s.run(async () => {
    const id = current.value!.id;
    await api(`/gatherings/${id}/response`, 'PUT', {status});
    await loadGathering(id);
    s.gatherings = await api<Gathering[]>('/gatherings');
    toast(status === 'submitted' ? '已告诉主厨：我选好了' : status === 'skipped' ? '已告知不参加，并清除本餐选菜' : '可以继续选菜了');
  });
}
function prepareFinal() {
  if (!current.value) return;
  const pending = pendingMembers(current.value).length;
  if (!pending) { go('final'); return; }
  uni.showModal({title:'还有家人未提交',content:`还有 ${pending} 人待提交，是否现在开始确认全家菜单？`,confirmText:'继续确认',success:r => {if(r.confirm) go('final');}});
}
function beginMeal(kind: 'lunch' | 'dinner') {
  beginCreate();
  gForm.value.date = mealDay.value;
  gForm.value.meal_type = kind;
  gForm.value.time = kind === 'lunch' ? '12:00' : '18:30';
  const deadline = new Date(`${mealDay.value}T${gForm.value.time}:00`);
  deadline.setHours(deadline.getHours() - 1);
  if (deadline.getTime() <= Date.now()) {
    const soon = new Date(Date.now() + 2 * 3600000);
    gForm.value.date = localDate(soon);
    gForm.value.time = soon.toTimeString().slice(0,5);
    deadline.setTime(soon.getTime() - 3600000);
    toast('常用开饭时间已过，请确认新的用餐时间');
  }
  gForm.value.order_date = localDate(deadline);
  gForm.value.order_time = deadline.toTimeString().slice(0,5);
}
const historyFilter = ref("all");
const historyStatus = ref("all");
const historyQuery = ref("");
const historyMeals = computed(() => s.gatherings
  .filter(g => historyFilter.value === "all" || mealKind(g) === historyFilter.value)
  .filter(g => historyStatus.value === "all" || g.status === historyStatus.value)
  .filter(g => (g.name + g.date + (g.menu_snapshot || []).map(d => d.name).join(' ')).includes(historyQuery.value.trim()))
  .sort((a, b) => b.date.localeCompare(a.date)));
const historyDays = computed(() => [...new Set(historyMeals.value.map(g => g.date.slice(0, 10)))]);
function historyDate(day: string) {
  const date = new Date(day + "T12:00:00");
  return `${date.getFullYear()}年${date.getMonth() + 1}月${date.getDate()}日 · ${["周日", "周一", "周二", "周三", "周四", "周五", "周六"][date.getDay()]}`;
}
const phone = ref(""),
  smsCode = ref(""),
  phoneEnabled = ref(false),
  demoEnabled = ref(false),
  codeSent = ref(false);
const profileAvatar = ref("");
const recipeTags = ref<string[]>([]);
const householdTags = [
  "家常菜",
  "快手菜",
  "孩子爱吃",
  "周末菜",
  "待客菜",
  "下饭菜",
];
const supplies = ref<
  {
    id: string;
    name: string;
    quantity: number;
    unit: string;
    complete: boolean;
  }[]
>([]);
async function replenish(f: FridgeItem) {
  await s.run(async () => {
    await api(`/fridge/${f.id}/replenish`, "POST");
    toast("已加入家庭补货清单");
  });
}
async function checkSupply(i: { id: string; complete: boolean }) {
  await s.run(async () => {
    await api(`/supplies/${i.id}`, "PUT", { complete: !i.complete });
    supplies.value = await api("/supplies");
  });
}
async function stockSupplies() { await chooseStock('supplies'); }
const allergies = ref(""),
  dislikes = ref(""),
  tastes = ref(""),
  familyRole = ref("");
const ingredientRows = ref([
  { name: "", quantity: 1, unit: "个", emoji: "🥗" },
]);
const conflicts = ref<{ did: string; severity: string; message: string }[]>([]);
const weekStart = ref(todayMonday()),
  weekDays = ref<Record<string, string[]>>({}),
  selectedWeekDay = ref("");
function todayMonday() {
  const d = new Date();
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  return localDate(d);
}
function localDate(d: Date) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
const weekDates = computed(() =>
  Array.from({ length: 7 }, (_, i) => {
    const d = new Date(weekStart.value + "T12:00:00");
    d.setDate(d.getDate() + i);
    return localDate(d);
  }),
);
const completedMeals = computed(() =>
  s.gatherings.filter((g) => g.status === "completed"),
);
function cookedCount(id: string) {
  return completedMeals.value.filter((g) => g.final_ids.includes(id)).length;
}
function lastCooked(id: string) {
  return (
    completedMeals.value
      .filter((g) => g.final_ids.includes(id))
      .map((g) => g.completed_at || g.date)
      .sort()
      .reverse()[0]
      ?.slice(0, 10) || "还没做过"
  );
}
function preferenceText(p: any) {
  return (
    [
      p.allergies?.length ? "过敏：" + p.allergies.join("、") : "",
      p.dislikes?.length ? "不吃：" + p.dislikes.join("、") : "",
      p.tastes?.join("、"),
      p.dietary_note,
    ]
      .filter(Boolean)
      .join(" · ") || "暂无忌口"
  );
}
function statusText(g: Gathering) {
  return (
    (
      {
        completed: "已完成",
        cancelled: "已取消",
        confirmed: "待做饭",
      } as Record<string, string>
    )[g.status] ||
    (g.order_deadline &&
    new Date(g.order_deadline.replace(" ", "T")).getTime() < Date.now()
      ? "点餐已截止"
      : "点餐中")
  );
}
function recommendationReason(d: Dish) {
  return (
    s.recommendations.find((x) => x.did === d.id)?.reasons.join(" · ") ||
    `冰箱已有 ${match(d)}% 食材`
  );
}
async function openWeek() {
  await s.run(async () => {
    const r = await api<{ days: Record<string, string[]> }>(
      "/week-plan?start=" + weekStart.value,
    );
    weekDays.value = r.days;
    go("week");
  });
}
async function saveWeek() {
  await s.run(async () => {
    await api("/week-plan", "PUT", {
      start: weekStart.value,
      days: weekDays.value,
    });
    modal.value = "";
    toast("这一周安排好了");
  });
}
async function copyLastWeek() {
  await s.run(async () => {
    const d = new Date(weekStart.value + "T12:00:00");
    d.setDate(d.getDate() - 7);
    const r = await api<{ days: Record<string, string[]> }>(
      "/week-plan?start=" + localDate(d),
    );
    const next: Record<string, string[]> = {};
    Object.entries(r.days).forEach(([day, ids]) => {
      const n = new Date(day + "T12:00:00");
      n.setDate(n.getDate() + 7);
      next[localDate(n)] = ids.filter((id) =>
        s.dishes.some((x) => x.id === id),
      );
    });
    await api("/week-plan", "PUT", { start: weekStart.value, days: next });
    weekDays.value = next;
    toast("已复制上周安排");
  });
}
async function stockPurchased() { await chooseStock('meal'); }
async function finishMeal() {
  await s.run(async () => {
    await api(`/gatherings/${current.value!.id}/cook`, "POST");
    await s.load();
    await loadGathering(current.value!.id);
    toast("记下这一餐，库存已更新");
  });
}
async function completeMeal() {
  await s.run(async () => {
    await api(`/gatherings/${current.value!.id}/complete`, "POST");
    await s.load();
    await loadGathering(current.value!.id);
    toast("辛苦啦，这一餐已完成");
  });
}
function repeatMeal() {
  const ids = current.value!.final_ids.filter(id => s.dishes.some(d => d.id === id));
  beginCreate();
  gForm.value.dish_ids = [...ids];
  if (!ids.length) toast("原菜单菜品已移除，请重新选菜");
}
async function cancelMeal() {
  uni.showModal({
    title: "取消这次点餐？",
    success: (r) => {
      if (r.confirm)
        s.run(async () => {
          await api(`/gatherings/${current.value!.id}/cancel`, "POST");
          await s.load();
          await loadGathering(current.value!.id);
        });
    },
  });
}
async function sendCode() {
  await s.run(async () => {
    await api("/auth/code", "POST", { phone: phone.value });
    codeSent.value = true;
    toast("验证码已发送，5分钟内有效");
  });
}
async function phoneLogin() {
  await s.run(async () => {
    const r = await api<{ token: string }>("/auth/phone", "POST", {
      phone: phone.value,
      code: smsCode.value,
      nickname: nickname.value,
    });
    uni.setStorageSync("token", r.token);
    await s.load();
    if (inviteToken.value) await acceptInvite();
  });
}
function chooseAvatar() {
  uni.showActionSheet({
    itemList: [
      "从相册选择",
      "拍照",
      ...(s.user?.avatar_url ? ["恢复默认头像"] : []),
    ],
    success: (choice) => {
      if (choice.tapIndex === 2) {
        s.run(async () => {
          await api("/users/me/avatar", "DELETE");
          await s.load();
        });
        return;
      }
      uni.chooseImage({
        count: 1,
        sizeType: ["compressed"],
        sourceType: choice.tapIndex === 0 ? ["album"] : ["camera"],
        success: (r) =>
          s.run(async () => {
            await uploadDishImage(r.tempFilePaths[0], "avatar");
            await s.load();
          }),
      });
    },
  });
}
const calendarTarget = ref<"meal" | "order">("meal");
const resultTools = ref(false);
function mealKind(g: Gathering) {
  return (
    g.meal_type ||
    (Number((g.date.split(/[ T]/)[1] || "18:30").split(":")[0]) < 15
      ? "lunch"
      : "dinner")
  );
}
function mealLabel(g: Gathering) {
  return mealKind(g) === "lunch" ? "午餐" : "晚餐";
}
function orderPeople(id: string) {
  const ids = new Set(
    current.value?.votes?.filter((v) => v.did === id).map((v) => v.uid) || [],
  );
  return current.value?.people?.filter((p) => ids.has(p.id)) || [];
}
const finalDishes = computed(
  () =>
    current.value?.final_ids
      .map((id) => current.value?.dishes?.find((d) => d.id === id))
      .filter((d): d is Dish => !!d) || [],
);
const confirmer = computed(
  () =>
    current.value?.people?.find((p) => p.id === current.value?.creator_id)
      ?.nickname || "家人",
);
const timeSlots = Array.from(
  { length: 48 },
  (_, i) =>
    `${String(Math.floor(i / 2)).padStart(2, "0")}:${i % 2 ? "30" : "00"}`,
);
const types = [
  { id: "daily", icon: "🍚", name: "家庭日常", desc: "今天也要好好吃饭" },
  { id: "family", icon: "🏡", name: "家庭聚餐", desc: "日常也值得用心" },
  { id: "friend", icon: "🥂", name: "朋友聚餐", desc: "相聚就是好时光" },
  { id: "birthday", icon: "🎂", name: "生日聚餐", desc: "把爱放进这一餐" },
  { id: "festival", icon: "🏮", name: "节日聚餐", desc: "团圆有滋有味" },
];
const today = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};
const gForm = ref({
  chef_id: "",
  allow_duplicate: false,
  name: "",
  type: "daily",
  meal_type: "dinner" as "lunch" | "dinner",
  date: today(),
  time: "18:30",
  order_date: today(),
  order_time: "17:00",
  location: "我们家",
  description: "",
  dish_ids: [] as string[],
  member_ids: [] as string[],
  allow_invites: false,
  birthday_person: "",
  birthday_date: today(),
  cake: true,
  cake_note: "",
  blessing: "生日快乐，每一岁都被爱包围。",
  festival: "中秋",
});
const fForm = ref({
  minimum: 0,
  name: "",
  quantity: 1,
  unit: "个",
  category: "蔬菜",
  emoji: "🥬",
  storage_type: "冷藏",
  purchase_date: today(),
  expire_date: "",
  note: "",
});
const dForm = ref({
  servings: 2,
  name: "",
  category: "荤菜",
  taste: "家常",
  cook_time: 20,
  spicy_level: "不辣",
  difficulty: "简单",
  description: "",
  allergens: "",
  ingredients: "",
  image: "/static/food/tomato.jpg",
});
const isCreator = computed(() => !!current.value && [current.value.creator_id, current.value.chef_id].includes(s.user?.id || ''));
const count = (id: string) =>
  current.value?.votes?.filter((v) => v.did === id).length || 0;
const voted = (id: string) =>
  !!current.value?.votes?.some((v) => v.did === id && v.uid === s.user?.id);
const match = (d: Dish) =>
  Math.round(
    (d.ingredients.filter((x) => available(s.fridge, x) >= x.quantity).length /
      d.ingredients.length) *
      100,
  );
const recommendations = computed(() =>
  s.recommendations
    .map((r) => s.dishes.find((d) => d.id === r.did))
    .filter((d): d is Dish => !!d),
);
const recommended = computed(() => {
  let a = recommendations.value;
  return [...a.slice(offset.value), ...a.slice(0, offset.value)].slice(0, 3);
});
const visibleDishes = computed(() =>
  (page.value === "favorites"
    ? s.dishes.filter((d) => s.favoriteIds.includes(d.id))
    : s.user?.family_id
      ? s.dishes
      : current.value?.dishes || []
  ).filter(
    (d) =>
      (category.value === "全部" ||
        d.category === category.value ||
        (category.value === "家常菜" &&
          (d.tags || ["家常菜"]).includes("家常菜")) ||
        (category.value === "收藏" && s.favoriteIds.includes(d.id))) &&
      (!search.value ||
        [d.name, d.taste, ...d.ingredients.map((i) => i.name)]
          .join()
          .includes(search.value)),
  ),
);
const visibleFridge = computed(() =>
  s.fridge.filter(
    (x) =>
      fridgeCategory.value === "全部" ||
      (fridgeCategory.value === "可用" && usable(x)) ||
      x.category === fridgeCategory.value ||
      (fridgeCategory.value === "临期" && expiring(x)) ||
      (fridgeCategory.value === "已过期" && expired(x)) ||
      (fridgeCategory.value === "库存不足" && x.quantity < (x.minimum || 0)),
  ),
);
const ranked = computed(() =>
  [...(current.value?.dishes || [])].sort((a, b) => count(b.id) - count(a.id)),
);
const shoppingVisible = computed(() =>
  shopping.value.filter((i) =>
    shopTab.value === "家里已有" ? i.quantity === 0 && !i.removed_from_menu && !i.needs_review : i.quantity > 0 || !!i.removed_from_menu || !!i.needs_review,
  ),
);
const allergyWarnings = computed(() => {
  let ds =
    page.value === "dish" && dish.value
      ? [dish.value]
      : (current.value?.dishes || []).filter((d) =>
          finalIds.value.includes(d.id),
        );
  const groups: Record<string, string[]> = {
    海鲜: ["鱼", "虾", "蟹", "贝", "蛤", "蚝"],
    牛奶: ["奶", "乳"],
    花生: ["花生"],
    鸡蛋: ["鸡蛋", "蛋液"],
  };
  return (current.value?.people || s.family?.people || [])
    .filter((p) =>
      ds.some((d) => {
        const ingredients = [
          ...d.allergens,
          ...d.ingredients.map((i) => i.name),
        ].join("、");
        return (
          [...(p.allergies || []), ...(p.dislikes || [])].some((x) =>
            (groups[x] || [x]).some((k) => ingredients.includes(k)),
          ) ||
          (d.spicy_level !== "不辣" && p.tastes?.includes("不吃辣"))
        );
      }),
    )
    .map((p) => `${p.nickname}：${preferenceText(p)}`);
});
const title = computed(
  () =>
    (
      ({
        home: "",
        menu: "我们的菜单",
        fridge: "我的冰箱",
        gatherings: "相聚的日子",
        history: "我们家的餐桌记忆",
        profile: "我的好食光",
        create: "创建聚餐",
        dish: "菜品详情",
        gathering: "点餐详情",
        result: "点餐结果",
        shopping: "采购清单",
        final: "确定今晚菜单",
        family: "我的家庭",
        recipe: "我的菜谱",
        discover: "发现好菜",
        recommend: "冰箱里的灵感",
        favorites: "我的爱吃收藏",
        week: "一周吃什么",
      }) as Record<string, string>
    )[page.value] ?? "一起吃饭",
);
const modalTitle = computed(
  () =>
    (
      ({
        fridge: editing.value ? "编辑食材" : "新鲜入库",
        recipe: editing.value ? "编辑菜谱" : "记录拿手菜",
        share: "把好食光分享出去",
        profile: "我的口味与忌口",
        join: "接受邀请",
        stockPlacement:"食材放在哪里",
        mealPicker:"为哪一餐点菜",
        about: "一起吃饭",
        week: "安排这一天",
        time: "选择时间",
        calendar:
          calendarTarget.value === "meal" ? "选择聚餐日期" : "选择点餐截止日期",
      }) as Record<string, string>
    )[modal.value],
);
const rootPages = ["home", "menu", "fridge", "history", "profile"];
let scrollTop = 0;
onPageScroll(e => { scrollTop = e.scrollTop; });
const backStack: {page:string; scroll:number; search:string; category:string; current:Gathering|null; dish:Dish|null}[] = [];
function go(p: string) {
  if (p === page.value) return;
  if (rootPages.includes(p)) backStack.length = 0;
  else backStack.push({page:page.value,scroll:scrollTop,search:search.value,category:category.value,current:current.value,dish:dish.value});
  page.value = p;
  s.error = "";
  scrollTop = 0;
  uni.pageScrollTo({ scrollTop: 0, duration: 0 });
}
async function goBack() {
  const previous = backStack.pop();
  if (!previous) { go('home'); return; }
  page.value = previous.page;
  search.value = previous.search;
  category.value = previous.category;
  current.value = previous.current;
  dish.value = previous.dish;
  s.error = '';
  await nextTick();
  uni.pageScrollTo({scrollTop:previous.scroll,duration:0});
  if (['gathering','result'].includes(page.value) && current.value) {
    const id = current.value.id;
    await s.run(async () => {
      await loadGathering(id);
      if (page.value === 'gathering' && ['confirmed','completed'].includes(current.value!.status)) page.value = 'result';
    });
  }
}
function backToHistory() {
  if (backStack[backStack.length - 1]?.page === 'history') return goBack();
  go('history');
}
function toggle(arr: string[], id: string) {
  const i = arr.indexOf(id);
  if (i < 0) arr.push(id);
  else arr.splice(i, 1);
}
function eventValue(e: any) {
  return e.detail.value;
}
function toast(t: string) {
  uni.showToast({ title: t, icon: "none" });
}
async function boot() {
  initializing.value = true;
  bootError.value = "";
  try {
    const options = await api<{
      phone_enabled: boolean;
      demo_enabled: boolean;
    }>("/auth/options");
    phoneEnabled.value = options.phone_enabled;
    demoEnabled.value = options.demo_enabled;
    if (uni.getStorageSync("token")) {
      await s.load();
      if (inviteToken.value) await acceptInvite();

    }
  } catch (e) {
    bootError.value = (e as Error).message;
  } finally {
    initializing.value = false;
  }
}
async function login(demo: boolean) {
  await s.run(async () => {
    let code = "";
    if (!demo) {
      code = await new Promise<string>((resolve, reject) =>
        uni.login({
          provider: "weixin",
          success: (r) => resolve(r.code),
          fail: () => reject(new Error("请在微信小程序中使用微信登录")),
        }),
      );
    }
    await s.login(nickname.value, demo, code);
    if (inviteToken.value) await acceptInvite();
    await s.load();
  });
}
async function createFamily() {
  await s.run(async () => {
    await api("/families", "POST", {
      name: familyName.value,
      demo: demoSeed.value,
    });
    await s.load();
    modal.value = "";
    go("home");
  });
}
async function acceptInvite() {
  if (!inviteToken.value) return;
  const path =
    inviteKind.value === "family" ? "/families/join" : "/gatherings/join";
  const r = await api<Gathering>(path, "POST", { token: inviteToken.value });
  inviteToken.value = "";
  if (inviteKind.value !== "family") {
    await loadGathering(r.id);
    go("gathering");
  }
  await s.load();
}
async function loadGathering(id: string) {
  current.value = await api<Gathering>("/gatherings/" + id);
  conflicts.value = await api(`/gatherings/${id}/conflicts`);
  finalServings.value = current.value.servings || 2;
  finalRevision.value = current.value.shopping_revision || 0;
  finalIds.value = [
    ...(current.value.final_ids.length
      ? current.value.final_ids
      : current.value.dish_ids),
  ];
}
async function openGathering(g: Gathering) {
  await s.run(async () => {
    const previous = current.value;
    const depth = backStack.length;
    await loadGathering(g.id);
    gTab.value = "菜品";
    resultTools.value = false;
    go(
      ["confirmed", "completed"].includes(current.value!.status)
        ? "result"
        : "gathering",
    );
    if(backStack.length > depth) backStack[backStack.length-1].current=previous;
  });
}
function openDish(d: Dish) {
  go("dish");
  dish.value = d;
}
function selectedMealLabel() {
  return current.value ? `${current.value.date.slice(5,10)} ${mealLabel(current.value)}` : '';
}
const selectableMeals = computed(() => s.gatherings.filter(g=>g.status==='voting' && new Date((g.order_deadline||g.date).replace(' ','T')).getTime()>Date.now()));
async function openMealPicker(d?:Dish) {
  pendingDish.value=d || null;
  await s.run(async()=>{s.gatherings=await api<Gathering[]>('/gatherings');modal.value='mealPicker';});
}
async function selectMeal(g:Gathering) {
  await s.run(async()=>{await loadGathering(g.id);modal.value='';});
  const d=pendingDish.value;pendingDish.value=null;
  if(d) await vote(d);
}
async function vote(d: Dish) {
  if(!current.value || !ballotOpen.value) { await openMealPicker(d); return; }
  await s.run(async () => {
    if(!current.value!.dish_ids.includes(d.id)) throw new Error('这道菜不在本餐候选菜中，请联系主厨添加');
    await api(`/gatherings/${current.value!.id}/votes/${d.id}`, voted(d.id) ? 'DELETE' : 'POST');
    await loadGathering(current.value!.id);
  });
}
async function tonight() { await openMealPicker(); }
function beginCreate() {
  if (!s.family) {
    toast("请先加入家庭");
    return;
  }
  editingGathering.value = "";
  gForm.value.chef_id = s.user!.id;
  gForm.value.allow_duplicate = false;
  gForm.value.name = "今天家庭点菜";
  gForm.value.type = "daily";
  const meal = new Date(Date.now() + 7200000),
    deadline = new Date(Date.now() + 3600000);
  gForm.value.date = localDate(meal);
  gForm.value.time = meal.toTimeString().slice(0, 5);
  gForm.value.meal_type = meal.getHours() < 15 ? "lunch" : "dinner";
  gForm.value.order_date = localDate(deadline);
  gForm.value.order_time = deadline.toTimeString().slice(0, 5);
  gForm.value.dish_ids = recommendations.value.slice(0, 6).map((d) => d.id);
  gForm.value.member_ids = s.family?.members || [];
  go("create");
}
function editGathering() {
  if (!current.value) return;
  const g = current.value;
  editingGathering.value = g.id;
  gForm.value = {
    ...gForm.value,
    ...g,
    meal_type: mealKind(g),
    date: g.date.split(" ")[0],
    time: g.date.split(" ")[1] || "18:30",
    order_date: (g.order_deadline || g.date).split(" ")[0],
    order_time: (g.order_deadline || g.date).split(" ")[1] || "17:00",
    dish_ids: [...g.dish_ids],
    member_ids: g.members.filter((id) => s.family?.members.includes(id)),
    birthday_date: (g as any).birthday_date || today(),
  };
  go("create");
}
async function saveGathering() {
  if (!editingGathering.value && !gForm.value.allow_duplicate) {
    await s.load();
    const existing=s.gatherings.find(g => g.date.slice(0,10) === gForm.value.date && mealKind(g) === gForm.value.meal_type && ['voting','confirmed'].includes(g.status));
    if (existing) {
      uni.showModal({title:'这餐已有安排',content:`${existing.name}，是否进入已有餐次？取消后可勾选“另建一场”继续。`,success:r => { if(r.confirm) openGathering(existing); }});
      return;
    }
  }
  await s.run(async () => {
    if (!gForm.value.name.trim()) throw new Error("给聚餐起一个名字吧");
    if (!gForm.value.dish_ids.length) throw new Error("至少选择一道菜");
    const mealAt = gForm.value.date + " " + gForm.value.time;
    const orderAt = gForm.value.order_date + " " + gForm.value.order_time;
    if (
      orderAt >= mealAt ||
      new Date(orderAt.replace(" ", "T")).getTime() <= Date.now()
    )
      throw new Error("请设置未来的截止时间，且早于开饭时间");
    const g = await api<Gathering>(
      "/gatherings" +
        (editingGathering.value ? "/" + editingGathering.value : ""),
      editingGathering.value ? "PUT" : "POST",
      {
        ...gForm.value,
        date: mealAt,
        order_deadline: orderAt,
        servings: Math.max(
          1,
          new Set([s.user!.id, ...gForm.value.member_ids]).size,
        ),
      },
    );
    await s.load();
    await loadGathering(g.id);
    go("gathering");
    pendingDish.value = null;
  });
}
function openCalendar(target: "meal" | "order") {
  calendarTarget.value = target;
  modal.value = "calendar";
}
function chooseCalendar(value: string) {
  if (calendarTarget.value === "meal") {
    gForm.value.date = value;
    if (gForm.value.order_date > value) gForm.value.order_date = value;
  } else {
    gForm.value.order_date = value;
  }
  modal.value = "";
}
function editFridge(f?: FridgeItem) {
  editing.value = f?.id || "";
  fForm.value = f
    ? {
        ...f,
        minimum: f.minimum || 0,
        purchase_date: f.purchase_date || today(),
        expire_date: f.expire_date || "",
      }
    : {
        name: "",
        quantity: 1,
        unit: "个",
        category: "蔬菜",
        emoji: "🥬",
        storage_type: "冷藏",
        minimum: 0,
        purchase_date: today(),
        expire_date: "",
        note: "",
      };
  modal.value = "fridge";
}
async function saveFridge() {
  await s.run(async () => {
    await api(
      "/fridge" + (editing.value ? "/" + editing.value : ""),
      editing.value ? "PUT" : "POST",
      {
        ...fForm.value,
        quantity: Number(fForm.value.quantity),
        expire_date: fForm.value.expire_date || null,
      },
    );
    await s.load();
    modal.value = "";
    toast("食材已放进冰箱");
  });
}
async function removeFridge() {
  uni.showModal({
    title: "移除这份食材？",
    content: "确认已经用完或需要丢弃。",
    success: (r) => {
      if (r.confirm)
        s.run(async () => {
          await api("/fridge/" + editing.value, "DELETE");
          await s.load();
          modal.value = "";
        });
    },
  });
}
function editDish(d?: Dish) {
  recipeTags.value = [...(d?.tags || ["家常菜"])];
  ingredientRows.value = d
    ? d.ingredients.map((i) => ({ ...i }))
    : [{ name: "", quantity: 1, unit: "个", emoji: "🥗" }];
  editing.value = d?.id || "";
  dForm.value = d
    ? {
        ...d,
        servings: d.servings || 2,
        allergens: d.allergens.join("、"),
        ingredients: d.ingredients
          .map((x) => `${x.name},${x.quantity},${x.unit}`)
          .join("\n"),
      }
    : {
        servings: 2,
        name: "",
        category: "荤菜",
        taste: "家常",
        cook_time: 20,
        spicy_level: "不辣",
        difficulty: "简单",
        description: "",
        allergens: "",
        ingredients: "",
        image: "/static/food/tomato.jpg",
      };
  modal.value = "recipe";
}
async function saveDish() {
  await s.run(async () => {
    const ingredients = ingredientRows.value.map((i) => ({
      ...i,
      name: i.name.trim(),
      quantity: Number(i.quantity),
    }));
    await api(
      "/dishes" + (editing.value ? "/" + editing.value : ""),
      editing.value ? "PUT" : "POST",
      {
        ...dForm.value,
        cook_time: Number(dForm.value.cook_time),
        tags: recipeTags.value,
        ingredients,
        allergens: dForm.value.allergens.split(/[、,，]/).filter(Boolean),
      },
    );
    await s.load();
    if (dish.value?.id === editing.value)
      dish.value = s.dishes.find((d) => d.id === editing.value) || null;
    modal.value = "";
    toast("菜谱已保存");
  });
}
async function chooseDishImage() {
  uni.chooseImage({
    count: 1,
    sizeType: ["compressed"],
    sourceType: ["album", "camera"],
    success: (result) =>
      s.run(async () => {
        const uploaded = await uploadDishImage(result.tempFilePaths[0]);
        dForm.value.image = uploaded.url;
        toast("图片上传成功");
      }),
  });
}
async function toggleFavorite(d: Dish) {
  await s.run(async () => {
    const selected = s.favoriteIds.includes(d.id);
    await api(`/dishes/${d.id}/favorite`, selected ? "DELETE" : "POST");
    await s.load();
    toast(selected ? "已取消收藏" : "已加入爱吃收藏");
  });
}
async function removeDish(target?: Dish) {
  const id = target?.id || editing.value;
  if (!id) return;
  uni.showModal({
    title: `删除「${target?.name || dForm.value.name}」？`,
    content: "会从家庭菜谱和未确定的候选菜单中移除，已确定的菜单保留记录。",
    success: (r) => {
      if (r.confirm)
        s.run(async () => {
          await api("/dishes/" + id, "DELETE");
          await s.load();
          if (current.value) await loadGathering(current.value.id);
          if (dish.value?.id === id) {
            dish.value = null;
            if (page.value === "dish") go("menu");
          }
          modal.value = "";
          toast("菜品已删除");
        });
    },
  });
}
async function confirmMenu() {
  const severe = conflicts.value.filter(
    (x) => x.severity === "allergy" && finalIds.value.includes(x.did),
  );
  let confirmed = false;
  if (severe.length) {
    confirmed = await new Promise<boolean>((resolve) =>
      uni.showModal({
        title: "菜单含家人过敏的食材",
        content:
          severe.map((x) => x.message).join("；") +
          "。请确认已与家人沟通并调整做法，仍要保留吗？",
        confirmText: "确认保留",
        success: (r) => resolve(!!r.confirm),
        fail: () => resolve(false),
      }),
    );
    if (!confirmed) return;
  }
  await s.run(async () => {
    if (!finalIds.value.length) throw new Error("至少选择一道菜");
    const preview=await api<{changes:{kind:string;name:string;unit:string;before:number;after:number;purchased:number;needed:number}[];revision:number;unchanged:boolean;added_dishes:string[];removed_dishes:string[];before_servings:number;servings:number}>(`/gatherings/${current.value!.id}/final-menu/preview`,'POST',{dish_ids:finalIds.value,servings:finalServings.value,expected_revision:finalRevision.value});
    if(!preview.unchanged && current.value!.status==='confirmed') {
      const summary=[preview.added_dishes.length?'新增菜品：'+preview.added_dishes.join('、'):'',preview.removed_dishes.length?'移除菜品：'+preview.removed_dishes.join('、'):'',`用餐份数：${preview.before_servings} → ${preview.servings} 人份`].filter(Boolean).join('\n');
      const text=summary+'\n'+preview.changes.map(i=>`${i.kind==='added'?'新增':i.kind==='removed'?'移除':'用量变化'} ${i.name}：${i.before} → ${i.after}${i.unit}${i.purchased?`；原已购 ${i.purchased}${i.unit}，新需采购 ${i.needed}${i.unit}`:''}`).join('\n') || '仅调整用餐份数';
      const ok=await new Promise<boolean>(resolve=>uni.showModal({title:'核对菜单变化',content:text,confirmText:'确认保存',success:r=>resolve(!!r.confirm),fail:()=>resolve(false)}));
      if(!ok)return;
    }
    const r = await api<{ items: ShoppingItem[];revision:number }>(
      `/gatherings/${current.value!.id}/final-menu`,
      "POST",
      { dish_ids: finalIds.value, servings:finalServings.value, expected_revision:finalRevision.value, changes_confirmed:true, allergy_confirmed: confirmed },
    );
    setShopping(r);
    await loadGathering(current.value!.id);
    await s.load();
    resultTools.value = false;
    while (backStack.length && ['gathering','final','result'].includes(backStack[backStack.length-1].page)) backStack.pop();
    page.value = 'result';
    uni.pageScrollTo({scrollTop:0,duration:0});
  });
}
async function openShopping() {
  await s.run(async () => {
    supplies.value = await api("/supplies");
    if (!current.value || current.value.status !== "confirmed") {
      const g = s.gatherings.find((g) => g.status === "confirmed");
      if (g) await loadGathering(g.id);
    }
    if (!current.value || current.value.status !== "confirmed") {
      shopping.value = [];
      go("shopping");
      return;
    }
    await reloadShopping();
    go("shopping");
  });
}
async function checkItem(i: ShoppingItem) {
  if(i.stocked)return;
  await s.run(async()=>{
    try {setShopping(await api(`/gatherings/${current.value!.id}/shopping-list/${i.id}`,'PUT',{complete:i.needs_review?true:!i.complete,expected_revision:shoppingRevision.value}));}
    catch(e) {await reloadShopping();throw e;}
  });
}
async function allDone() {
  await s.run(async()=>{
    try {
      for(const i of shopping.value.filter(i=>i.quantity>0&&!i.complete)) {
        setShopping(await api(`/gatherings/${current.value!.id}/shopping-list/${i.id}`,'PUT',{complete:true,expected_revision:shoppingRevision.value}));
      }
    } catch(e) {await reloadShopping();throw e;}
    toast('采购完成，准备开饭！');
  });
}
async function switchGTab(t: string) {
  gTab.value = t;
  if (t === "留言")
    await s.run(async () => {
      messages.value = await api<Message[]>(
        `/gatherings/${current.value!.id}/messages`,
      );
    });
}
async function sendMessage() {
  await s.run(async () => {
    await api(`/gatherings/${current.value!.id}/messages`, "POST", {
      content: message.value,
    });
    message.value = "";
    messages.value = await api<Message[]>(
      `/gatherings/${current.value!.id}/messages`,
    );
  });
}
const shareKind = ref("gathering");
function share(kind = "gathering") {
  shareKind.value = kind;
  const token = kind === "family" ? s.family?.invite : current.value?.invite;
  if (!token) {
    toast("本次聚餐未开放成员邀请");
    return;
  }
  shareText.value = `一起来${kind === "family" ? s.family?.name : current.value?.name}吧！\n邀请口令：${token}`;
  // #ifdef H5
  shareText.value += `\n${location.origin}/?invite=${token}&kind=${kind}`;
  // #endif
  modal.value = "share";
}
function copy() {
  uni.setClipboardData({
    data: shareText.value,
    success: () => toast("已复制，发给家人朋友吧"),
  });
}
function shareShopping() {
  shareText.value =
    `${current.value?.name} · 采购清单\n` +
    shopping.value
      .filter((i) => i.quantity > 0)
      .map((i) => `${i.complete ? "✓" : "□"} ${i.name} ${i.quantity}${i.unit}`)
      .join("\n");
  modal.value = "share";
}
function randomDish() {
  if (!s.dishes.length) {
    toast("先添加几道家常菜吧");
    return;
  }
  openDish(s.dishes[Math.floor(Math.random() * s.dishes.length)]);
}
function editProfile() {
  profileAvatar.value = s.user?.avatar_url || "";
  allergies.value = s.user?.allergies?.join("、") || "";
  dislikes.value = s.user?.dislikes?.join("、") || "";
  tastes.value = s.user?.tastes?.join("、") || "";
  familyRole.value = s.user?.role || "";
  nickname.value = s.user?.nickname || "";
  profileNote.value = s.user?.dietary_note || "";
  modal.value = "profile";
}
async function saveProfile() {
  await s.run(async () => {
    await api("/users/me", "PUT", {
      nickname: nickname.value,
      dietary_note: profileNote.value,
      avatar_url: profileAvatar.value,
      allergies: allergies.value
        .split(/[、,，]/)
        .map((x) => x.trim())
        .filter(Boolean),
      dislikes: dislikes.value
        .split(/[、,，]/)
        .map((x) => x.trim())
        .filter(Boolean),
      tastes: tastes.value
        .split(/[、,，]/)
        .map((x) => x.trim())
        .filter(Boolean),
      role: familyRole.value,
    });
    await s.load();
    if (current.value) await loadGathering(current.value.id);
    modal.value = "";
  });
}
async function memberAction(id: string, transfer = false) {
  uni.showModal({
    title: transfer ? "将家庭管理权交给此成员？" : "将此成员移出家庭？",
    success: (r) => {
      if (r.confirm)
        s.run(async () => {
          await api(
            transfer ? "/families/admin/" + id : "/families/members/" + id,
            transfer ? "PUT" : "DELETE",
          );
          await s.load();
        });
    },
  });
}
onShareAppMessage(() => ({
  title:
    shareKind.value === "family"
      ? "来" + s.family?.name + "，一起吃饭"
      : current.value?.name || "一起吃饭，让每一餐更温暖",
  path: `/pages/home/index?invite=${shareKind.value === "family" ? s.family?.invite || "" : current.value?.invite || ""}&kind=${shareKind.value}`,
}));
onLoad((q: any) => {
  if (q?.invite) {
    inviteToken.value = q.invite;
    inviteKind.value = q.kind || "gathering";
  }
});
onMounted(() => {
  // #ifdef H5
  const q = new URLSearchParams(location.search);
  if (q.has("invite")) {
    inviteToken.value = q.get("invite") || "";
    inviteKind.value = q.get("kind") || "gathering";
  }
  // #endif
  boot();
});
const refreshTimer = setInterval(async () => {
  if (["home", "gathering", "result", "history"].includes(page.value) && !s.busy && !modal.value) {
    try {
      if (['home','history'].includes(page.value)) s.gatherings = await api<Gathering[]>('/gatherings');
      else if (current.value) await loadGathering(current.value.id);
    } catch { /* Retry on next refresh; foreground actions report errors. */ }
  }
  if (page.value === "shopping" && !s.busy) {
    try {
      supplies.value = await api("/supplies");
      if (!current.value || current.value.status !== "confirmed") return;
      await reloadShopping();
    } catch {
      /* foreground actions show connectivity errors */
    }
  }
}, 8000);
onUnmounted(() => clearInterval(refreshTimer));
</script>

<template>
  <view class="site-layout">
    <view class="desktop-brand"
      ><view class="brand-mark">食</view><text class="brand-name">一起吃饭</text
      ><text class="brand-caption">让每一餐，更温暖。</text
      ><view class="brand-divider" /><text class="brand-note"
        >家的味道，\n是有人问你想吃什么。</text
      ><view class="brand-bottom"
        >HOME IS WHERE WE EAT TOGETHER<text>好食光 · 因你而更美好</text></view
      ></view
    >
    <view class="app-shell">
      <view v-if="initializing" class="loading-screen"
        ><text class="empty-icon pulse">🍲</text
        ><text>正在准备好食光…</text></view
      >
      <view v-else-if="bootError" class="page"
        ><EmptyState icon="☁️" title="暂时没有连接上" :description="bootError"
          ><button class="primary" @click="boot">重新连接</button
          ><button
            class="text-button"
            @click="
              s.logout();
              bootError = '';
            "
          >
            返回登录
          </button></EmptyState
        ></view
      >
      <view v-else-if="!s.user" class="welcome page"
        ><view class="welcome-top"
          >一起吃饭 <text>GOOD FOOD, GOOD MOOD</text></view
        ><image
          class="welcome-photo"
          src="/static/food/hd/fan-qie-chao-dan.jpg"
          mode="aspectFill"
        /><text class="eyebrow">把日子过成喜欢的味道</text
        ><text class="welcome-title">一屋人，<br />一桌好食光。</text
        ><text class="muted">{{
          inviteToken
            ? "朋友邀请你一起点菜，登录后即可加入。"
            : "冰箱里的新鲜，家人心里的惦念，\n都在这一餐相遇。"
        }}</text
        ><input
          class="input"
          v-model="nickname"
          placeholder="怎么称呼你？"
          maxlength="30"
        /><view v-if="phoneEnabled" class="form"
          ><input
            class="input"
            v-model="phone"
            type="number"
            maxlength="11"
            placeholder="手机号"
          /><view class="row"
            ><input
              class="input grow"
              v-model="smsCode"
              maxlength="6"
              placeholder="验证码"
            /><button class="text-button" @click="sendCode">
              {{ codeSent ? "重新获取" : "获取验证码" }}
            </button></view
          ><button class="primary" @click="phoneLogin">
            登录 / 注册
          </button></view
        ><text v-else class="tiny muted"
          >手机号登录等待短信服务开通，已有体验身份请保留当前登录。</text
        ><button
          v-if="demoEnabled"
          class="primary"
          :loading="s.busy"
          @click="login(true)"
        >
          开启本地体验 →</button
        ><!-- #ifdef MP-WEIXIN --><button
          class="secondary"
          @click="login(false)"
        >
          微信登录</button
        ><!-- #endif --><text v-if="demoEnabled" class="tiny muted"
          >同一浏览器可返回原体验账号；清除浏览器数据后需要重新加入家庭</text
        ></view
      >
      <view v-else>
        <view v-if="title" class="page-header"
          ><text
            v-if="!rootPages.includes(page)"
            class="back"
            @click="goBack"
            >‹</text
          ><text class="header-title">{{ title }}</text
          ><text class="header-leaf">✳</text></view
        >
        <view v-if="s.busy" class="loading-line" />
        <view v-if="s.error" class="error-banner" @click="s.error = ''"
          >{{ s.error }} <text>×</text></view
        >
        <view
          v-if="!s.user.family_id && !current && page !== 'profile'"
          class="page"
          ><EmptyState
            icon="🏡"
            title="从一个温暖的家开始"
            description="创建家庭，收集大家喜欢的家常味道。"
          /><view class="card form"
            ><text class="label">家庭名称</text
            ><input
              class="input"
              v-model="familyName"
              placeholder="我们家"
            /><view class="row between"
              ><text>添加示例菜谱和冰箱食材</text
              ><switch
                color="#35A65A"
                :checked="demoSeed"
                @change="demoSeed = eventValue($event)" /></view
            ><button class="primary" :disabled="s.busy" @click="createFamily">创建我的家庭</button
            ><text class="separator-text">或者，加入家人朋友的邀请</text
            ><input
              class="input"
              v-model="inviteToken"
              placeholder="粘贴邀请口令"
            /><picker
              :range="['聚餐邀请', '家庭邀请']"
              @change="
                inviteKind =
                  Number(eventValue($event)) === 1 ? 'family' : 'gathering'
              "
              ><view class="input"
                >{{ inviteKind === "family" ? "家庭邀请" : "聚餐邀请" }} ⌄</view
              ></picker
            ><button class="secondary" :disabled="s.busy" @click="s.run(acceptInvite)">
              接受邀请
            </button></view
          ></view
        >
        <template v-else>
          <view v-if="page === 'week'" class="page"
            ><view class="section-heading"
              ><text class="section-sub">{{ weekStart }} 开始的一周</text
              ><button class="text-button" @click="copyLastWeek">
                复制上周
              </button></view
            ><view
              v-for="(day, i) in weekDates"
              :key="day"
              class="card week-day"
              ><view class="row between"
                ><text class="section-title"
                  >周{{ ["一", "二", "三", "四", "五", "六", "日"][i] }} ·
                  {{ day.slice(5) }}</text
                ><button
                  class="text-button"
                  @click="
                    selectedWeekDay = day;
                    weekDays[day] ||= [];
                    modal = 'week';
                  "
                >
                  添加 / 替换
                </button></view
              ><view class="chip-row"
                ><text
                  v-for="id in weekDays[day] || []"
                  :key="id"
                  class="chip"
                  >{{ s.dishes.find((d) => d.id === id)?.name }}</text
                ><text v-if="!weekDays[day]?.length" class="muted"
                  >留一点灵感给这一天</text
                ></view
              ></view
            ></view
          >
          <view v-if="page === 'home'" class="page home-page">
            <view class="greeting">
              <view class="home-topline">
                <text class="eyebrow">每一餐，都是小团圆</text>
                <button class="family-pill" @click="go('family')" :aria-label="`查看家庭：${s.family?.name || '做客中'}`">
                  <view class="family-emblem"><AppIcon name="home" :size="21" /></view>
                  <text class="family-name">{{ s.family?.name || '做客中' }}</text><text class="family-chevron">›</text>
                </button>
              </view>
              <view class="greeting-weather"><text class="greeting-title">{{ new Date().getHours() < 12 ? '早上好' : new Date().getHours() < 18 ? '下午好' : '晚上好' }}</text><WeatherBadge /></view>
              <view class="greeting-caption"><text>今天想吃点什么？</text><text class="pantry-caption">冰箱有 {{ counts.usable }} 批新鲜待用</text></view>
            </view>
            <view class="meal-day-picker"><button v-for="day in mealDays" :key="day.value" class="day-option" :class="{selected:mealDay===day.value}" @click="mealDay=day.value">{{ day.label }} · {{ day.value.slice(5) }}</button></view>
            <view class="daily-meals">
              <view v-for="kind in (['lunch','dinner'] as const)" :key="kind" class="daily-meal-card" :class="kind">
                <view class="meal-slot-heading"><view class="meal-slot-icon"><AppIcon :name="kind === 'lunch' ? 'sun' : 'moon'" :size="22" /></view><text class="meal-slot-title">{{ kind === 'lunch' ? '午餐' : '晚餐' }}</text></view>
                <view v-for="g in dayMeals(kind)" :key="g.id" class="meal-arrangement" @click="openGathering(g)">
                  <view class="row between"><text class="card-title">{{ g.name }}</text><text class="pill">{{ statusText(g) }}</text></view>
                  <text class="tiny muted">{{ g.date.slice(11) }} · {{ chefName(g) }} 主厨</text>
                  <text v-if="g.status==='voting'" class="meal-progress">{{ responseProgress(g) }}</text>
                  <text v-else class="meal-progress">已确定 {{ g.final_ids.length }} 道菜</text>
                  <text class="meal-cta">{{ g.status==='voting' ? '进去选菜 →' : '查看这餐菜单 →' }}</text>
                </view>
                <view v-if="!dayMeals(kind).length" class="meal-empty"><text class="muted">给这顿饭留一点期待</text><button class="secondary" @click="beginMeal(kind)">安排{{ kind==='lunch' ? '午餐' : '晚餐' }}</button></view>
              </view>
            </view>
            <view v-if="chefTasks.length" class="chef-tasks"><text class="section-title">我的主厨待办 · {{ chefTasks.length }}</text><view v-for="g in chefTasks" :key="g.id" class="chef-task" @click="openGathering(g)"><view><text>{{ g.date.slice(0,10) }} {{ mealLabel(g) }} · {{ g.name }}</text><text class="tiny muted">{{ g.status==='confirmed' ? '菜单已定，做好后记得标记完成' : pendingMembers(g).length ? `还有 ${pendingMembers(g).length} 人待提交` : '大家已回应，可以确认菜单了' }}</text></view><text class="meal-cta">{{ g.status==='confirmed' ? '去做饭 ›' : '查看进度 ›' }}</text></view></view>
            <FamilyPet />
            <view class="hero-grid"
              ><view class="hero-card dinner" @click="beginCreate"
                ><view
                  ><text class="hero-title">今晚吃什么？</text
                  ><text class="hero-copy"
                    >家里人一起选几道菜吧<br />把喜欢端上餐桌</text
                  ><text class="hero-link">开始点菜 →</text></view
                ><text class="hero-art">🍲</text></view
              ><view class="hero-card create" @click="openWeek"
                ><text class="create-icon">＋</text
                ><text class="hero-title">一周菜单</text
                ><text class="hero-copy"
                  >提前想好<br />每天吃点不一样的</text
                ></view
              ></view
            >
            <view class="quick-grid"
              ><view @click="go('fridge')"
                ><view class="quick-icon blue"><AppIcon name="fridge" :size="24" /></view><text>冰箱库存</text
                ><text class="tiny muted"
                  >共 {{ counts.total }} 批 · 可用 {{ counts.usable }} 批</text
                ></view
              ><view @click="go('menu')"
                ><view class="quick-icon amber"><AppIcon name="book" :size="24" /></view><text>菜谱</text
                ><text class="tiny muted">跟着冰箱吃</text></view
              ><view @click="go('history')"
                ><view class="quick-icon pink"><AppIcon name="history" :size="24" /></view><text>点餐记录</text
                ><text class="tiny muted">看看每餐吃什么</text></view
              ><view @click="go('family')"
                ><view class="quick-icon coral"><AppIcon name="people" :size="24" /></view><text>家庭</text
                ><text class="tiny muted">记住大家的喜欢</text></view
              ></view
            >
            <view
              v-if="counts.expiring > 0"
              class="fresh-tip expiring-banner"
              @click="go('fridge'); fridgeCategory = '临期'"
              ><text>🌱</text
              ><text
                >{{
                  counts.expiring
                }}
                批食材临期，今天把它们做成美味吧</text
              ><text>›</text></view
            >
            <view class="section-heading"
              ><view
                ><text class="section-title">今晚吃这些怎么样？</text
                ><text class="section-sub">从冰箱出发，刚刚好的美味</text></view
              ><button
                class="text-button"
                @click="offset = (offset + 3) % Math.max(1, s.dishes.length)"
              >
                ⟳ 换一批
              </button></view
            >
            <view class="recommend-grid"
              ><view v-for="d in recommended" :key="d.id"
                ><DishCard
                  :dish="d"
                  :meal-label="current && ballotOpen ? selectedMealLabel() : undefined"
                  :count="count(d.id)"
                  :selected="voted(d.id)"
                  @open="openDish(d)"
                  @vote="vote(d)"
                /><text class="tiny recommendation-reason">{{
                  recommendationReason(d)
                }}</text></view
              ></view
            ><EmptyState
              v-if="!s.dishes.length"
              title="第一道拿手菜，是什么？"
              description="在我的菜谱里添加你的家常味道。"
            />
            <view class="section-heading"
              ><view
                ><text class="section-title">最近点菜</text
                ><text class="section-sub">有人期待的饭，总是格外香</text></view
              ><text class="muted tiny" @click="go('gatherings')"
                >全部 ›</text
              ></view
            >
            <view
              v-for="g in s.gatherings.slice(-2).reverse()"
              :key="g.id"
              class="gathering-card"
              :class="g.type"
              @click="openGathering(g)"
              ><text class="gathering-icon">{{
                types.find((t) => t.id === g.type)?.icon
              }}</text
              ><view class="grow"
                ><text class="card-title">{{ g.name }}</text
                ><text class="tiny muted"
                  >{{ mealLabel(g) }} {{ g.date }} ·
                  {{ g.members.length }} 人相聚</text
                ><text v-if="g.order_deadline" class="tiny order-hint"
                  >点餐截止 {{ g.order_deadline }}</text
                ></view
              ><text class="pill">{{ statusText(g) }}</text></view
            >
            <view
              v-if="!s.gatherings.length"
              class="gathering-card"
              @click="beginCreate"
              ><text class="gathering-icon">🥘</text
              ><view
                ><text class="card-title">下一次相聚，从这里开始</text
                ><text class="tiny muted">约一顿饭，见想见的人</text></view
              ><text class="grow right">＋</text></view
            >
            <text class="home-footer">♡ 好好吃饭，就是好好生活</text>
          </view>
          <view
            v-else-if="
              page === 'menu' ||
              page === 'recommend' ||
              page === 'recipe' ||
              page === 'favorites'
            "
            class="page"
          >
            <button v-if="(page === 'menu' || page === 'recipe') && s.user?.family_id" class="discover-entry" @click="go('discover')"><view class="discover-entry-icon">✧</view><view class="grow"><text class="card-title">发现好菜</text><text class="tiny muted">食材搭一搭，把新味道带回家</text></view><text>›</text></button>
            <view v-if="current" class="context-pill" @click="openGathering(current)"
              >正在为 {{ current.date.slice(0,10) }} {{ mealLabel(current) }}「{{ current.name }}」选菜 · {{ statusText(current) }} <text>›</text></view
            ><view v-if="current" class="row between"><button class="text-button" @click="current=null">结束本餐选菜</button><button class="text-button" @click="openMealPicker()">切换餐次</button></view
            ><view class="search-box"
              ><text>⌕</text
              ><input
                v-model="search"
                placeholder="搜索菜品、食材或口味…" /></view
            ><CategoryTabs
              v-model="category"
              :items="['全部', '家常菜', '荤菜', '素菜', '汤', '主食', '收藏']"
            />
            <view v-if="page === 'recommend'" class="fresh-tip"
              >🌱 优先推荐食材齐全、用到临期食材和你常点的菜品</view
            ><view v-if="page === 'favorites'" class="favorite-summary"
              ><text>♥</text
              ><view class="grow"
                ><text>爱吃的家常味</text
                ><text class="tiny muted"
                  >收藏 {{ s.favoriteIds.length }} 道 · 点过
                  {{ Object.values(s.frequencies).reduce((a, b) => a + b, 0) }}
                  次</text
                ></view
              ></view
            ><button
              v-if="(page === 'recipe' || page === 'menu') && s.isOwner"
              class="secondary add-recipe"
              @click="editDish()"
            >
              ＋ 记录一道拿手菜</button
            ><view class="dish-grid"
              ><view
                v-for="d in page === 'recommend'
                  ? recommendations.filter((d) => visibleDishes.includes(d))
                  : visibleDishes"
                :key="d.id"
                ><DishCard
                  :dish="d"
                  :meal-label="current && ballotOpen ? selectedMealLabel() : undefined"
                  :count="count(d.id)"
                  :selected="voted(d.id)"
                  :match="page === 'recommend' ? match(d) : undefined"
                  @open="openDish(d)"
                  @vote="vote(d)"
                /><text v-if="page === 'favorites'" class="frequency-label"
                  >点过 {{ s.frequencies[d.id] || 0 }} 次</text
                ></view
              ></view
            ><EmptyState
              v-if="!visibleDishes.length"
              title="还没有找到这道菜"
              description="换个关键词，或记录一道新菜谱吧。"
            />
          </view>
          <view v-else-if="page === 'discover'" class="page"><RecipeDiscovery /></view>
          <view v-else-if="page === 'dish' && dish" class="page detail-page"
            ><image
              class="detail-photo"
              :src="dish.image"
              mode="aspectFill"
            /><view class="detail-heading"
              ><text class="detail-title">{{ dish.name }}</text
              ><text class="muted">{{ dish.taste }}</text
              ><view class="row between"
                ><view
                  ><text class="vote-count"
                    ><text class="heart">♥</text>
                    {{ count(dish.id) }} 人想吃</text
                  ><text class="frequency-label"
                    >历史点过 {{ s.frequencies[dish.id] || 0 }} 次 · 做过
                    {{ cookedCount(dish.id) }} 次 · 最近：{{
                      lastCooked(dish.id)
                    }}</text
                  ></view
                ><button
                  class="vote-btn large"
                  :class="{ selected: voted(dish.id) }"
                  @click="vote(dish)"
                >
                  {{ current && ballotOpen ? (voted(dish.id) ? "撤回本餐" : `为 ${selectedMealLabel()} 点菜`) : "选择餐次" }}
                </button></view
              ><button
                class="favorite-button"
                :class="{ selected: s.favoriteIds.includes(dish.id) }"
                @click="toggleFavorite(dish)"
              >
                {{
                  s.favoriteIds.includes(dish.id)
                    ? "♥ 已加入爱吃收藏"
                    : "♡ 收藏为爱吃"
                }}
              </button></view
            ><view class="tag-row"
              ><text>{{ dish.category }}</text
              ><text>{{ dish.spicy_level }}</text
              ><text>约{{ dish.cook_time }}分钟</text
              ><text>{{ dish.difficulty }}</text></view
            ><text class="description muted">{{ dish.description }}</text
            ><view class="section-heading"
              ><text class="section-title">所需食材</text
              ><text
                class="green tiny"
                @click="go('fridge')"
                v-if="s.user.family_id"
                >看看冰箱 ›</text
              ></view
            ><view class="card ingredient-card"
              ><IngredientRow
                v-for="i in dish.ingredients"
                :key="i.name + i.unit"
                :item="i"
                :stock="
                  s.user.family_id ? available(s.fridge, i) : undefined
                " /></view
            ><view v-if="allergyWarnings.length" class="warning"
              >⚠ 忌口提醒：{{ allergyWarnings.join("；") }}</view
            ><view v-if="s.user.family_id" class="fresh-tip">{{
              match(dish) === 100
                ? "🌿 冰箱食材充足，可以做这道菜啦！"
                : "🧺 确定菜单后，将自动汇总缺少的食材。"
            }}</view
            ><view class="action-stack"
              ><view
                v-if="s.dishes.some((item) => item.id === dish?.id)"
                class="dish-actions"
                ><button class="dish-action" @click="editDish(dish)">
                  编辑菜品</button
                ><button class="dish-action remove" @click="removeDish(dish)">
                  删除菜品
                </button></view
              ><button class="primary" @click="vote(dish)">
                {{
                  current && ballotOpen ? (voted(dish.id) ? "撤回本餐" : `为 ${selectedMealLabel()} 点菜`) : "选择餐次点菜"
                }}</button
              ><button
                v-if="s.isOwner"
                class="secondary"
                @click="
                  openMealPicker(dish!)
                "
              >
                选择餐次点这道菜
              </button></view
            ></view
          >
          <view v-else-if="page === 'fridge'" class="page"
            ><view class="row between sub-header"
              ><text class="muted">把新鲜留住，把日子过好</text
              ><button
                v-if="s.isOwner"
                class="small-primary"
                @click="editFridge()"
              >
                ＋ 添加
              </button></view
            ><view class="stats-card"
              ><view
                ><text>{{ s.fridge.length }}</text
                ><text>总批次</text></view
              ><view><text>{{ counts.usable }}</text><text>可用批次</text></view
              ><view class="orange"
                ><text>{{
                  counts.expiring
                }}</text
                ><text>即将过期</text></view
              ><view class="red"
                ><text>{{ counts.expired }}</text
                ><text>已经过期</text></view
              ></view
            ><CategoryTabs
              v-model="fridgeCategory"
              :items="[
                '全部',
                '可用',
                '临期',
                '已过期',
                '库存不足',
                '蔬菜',
                '肉类',
                '水果',
                '蛋奶',
                '调料',
              ]"
            /><view class="card fridge-list"
              ><view
                v-for="f in visibleFridge"
                :key="f.id"
                class="fridge-row"
                @click="
                  s.isOwner
                    ? editFridge(f)
                    : toast(f.storage_type + ' · ' + (f.note || '新鲜好食材'))
                "
                ><text class="fridge-emoji">{{ f.emoji }}</text
                ><view class="grow"
                  ><text class="item-name">{{ f.name }}</text
                  ><text class="tiny muted">{{ f.storage_type }}</text></view
                ><text class="quantity">{{ f.quantity }}{{ f.unit }}</text
                ><text
                  class="expiry"
                  :class="days(f) < 0 ? 'expired' : days(f) <= 3 ? 'soon' : ''"
                  >{{
                    days(f) === 999
                      ? "未设期限"
                      : days(f) < 0
                        ? "已过期"
                        : days(f) === 0
                          ? "今天到期"
                          : `还有 ${days(f)} 天`
                  }}</text
                ><button
                  v-if="f.quantity < (f.minimum || 0)"
                  class="text-button"
                  @click.stop="replenish(f)"
                >
                  补货</button
                ><text class="chevron">›</text></view
              ></view
            ><EmptyState
              v-if="!visibleFridge.length"
              icon="🧊"
              title="这里还有新鲜的空间"
              description="把刚买的食材记下来吧。"
            /><view class="fresh-tip">🌿 过期食材不会计入可用库存</view></view
          >
          <view v-else-if="page === 'history'" class="page history-page">
            <view class="history-intro"><text class="history-eyebrow">一餐一饭 · 都是家的味道</text><text class="history-heading">把一起吃过的日子，<br />好好收藏。</text><text class="muted">翻开菜单，想起那天想吃这道菜的人。</text></view>
            <view class="segmented history-filters"><view v-for="f in [['all', '全部'], ['lunch', '☀ 午餐'], ['dinner', '☾ 晚餐']]" :key="f[0]" :class="{ active: historyFilter === f[0] }" @click="historyFilter = f[0]">{{ f[1] }}</view></view>
            <view class="search-box"><input v-model="historyQuery" placeholder="搜索菜名、聚餐或日期，如 2026-09" /></view>
            <view class="segmented history-filters"><view v-for="f in [['all', '全部'], ['voting', '待点餐'], ['confirmed', '待做饭'], ['completed', '已完成'], ['cancelled', '已取消']]" :key="f[0]" :class="{ active: historyStatus === f[0] }" @click="historyStatus = f[0]">{{ f[1] }}</view></view>
            <view v-for="day in historyDays" :key="day" class="history-day">
              <text class="history-date">{{ historyDate(day) }}</text>
              <view v-for="g in historyMeals.filter(g => g.date.slice(0, 10) === day)" :key="g.id" class="history-card" @click="openGathering(g)">
                <view class="row between"><text class="history-meal" :class="mealKind(g)">{{ mealKind(g) === 'lunch' ? '☀' : '☾' }} {{ mealLabel(g) }} · {{ g.date.slice(11, 16) }}</text><text class="pill">{{ g.status === 'voting' ? '待点餐' : statusText(g) }}</text></view>
                <text class="history-name">{{ g.name }}</text>
                <view class="history-photos"><image v-for="d in (g.menu_snapshot || []).slice(0, 4)" :key="d.id" :src="d.image" mode="aspectFill" /></view>
                <text class="muted tiny">{{ g.final_ids.length }} 道菜 · {{ g.members.length }} 位家人朋友</text>
                <view class="history-card-footer"><text>这一餐，大家点了什么</text><text>查看详情 ›</text></view>
              </view>
            </view>
            <EmptyState v-if="!historyMeals.length" icon="🍲" :title="s.gatherings.length ? '没有匹配的餐次' : '等一顿热乎乎的饭'" :description="s.gatherings.length ? '试试其他日期或菜名。' : '从安排第一餐开始，留下餐桌记忆。'" />
            <button v-if="!historyMeals.length" class="secondary" @click="s.gatherings.length ? (historyQuery='',historyFilter='all',historyStatus='all') : beginCreate()">{{ s.gatherings.length ? '清空筛选' : '安排第一餐' }}</button>
            <text class="home-footer">一起吃饭 v3.0 · 好好吃饭，慢慢相伴</text>
          </view>
          <view v-else-if="page === 'gatherings'" class="page"
            ><view class="section-heading"
              ><view
                ><text class="section-sub"
                  >平凡的日子，也值得好好相聚</text
                ></view
              ><button
                v-if="s.family"
                class="small-primary"
                @click="beginCreate"
              >
                ＋ 创建聚餐
              </button></view
            ><view
              v-for="g in [...s.gatherings].reverse()"
              :key="g.id"
              class="gathering-card tall"
              :class="g.type"
              @click="openGathering(g)"
              ><text class="gathering-icon">{{
                types.find((t) => t.id === g.type)?.icon
              }}</text
              ><view class="grow"
                ><text class="card-title">{{ g.name }}</text
                ><text class="tiny muted"
                  >{{ mealLabel(g) }} {{ g.date }}<br />{{ g.location }} ·
                  {{ g.members.length }} 人参与</text
                ><text v-if="g.order_deadline" class="tiny order-hint"
                  >点餐截止 {{ g.order_deadline }}</text
                ></view
              ><text class="pill">{{ statusText(g) }}</text></view
            ><EmptyState
              v-if="!s.gatherings.length"
              icon="🥂"
              title="期待下一次相聚"
              description="给朋友发个邀请，一起决定吃什么。"
            /><button class="secondary" @click="modal = 'join'">
              通过口令加入聚餐
            </button></view
          >
          <view v-else-if="page === 'create'" class="page"
            ><text class="section-title">今天，怎么一起吃？</text>
            <view class="form"><text>这餐主厨</text><view class="chip-row"><button v-for="p in s.family?.people" :key="p.id" class="chip" :class="{chosen:gForm.chef_id===p.id}" @click="gForm.chef_id=p.id">{{ p.nickname }}</button></view><label v-if="!editingGathering"><switch :checked="gForm.allow_duplicate" @change="gForm.allow_duplicate=eventValue($event)" />同日同餐已有安排时，另建一场</label></view
            ><view class="type-grid"
              ><view
                v-for="t in types"
                :key="t.id"
                class="type-card"
                :class="[t.id, { chosen: gForm.type === t.id }]"
                @click="gForm.type = t.id"
                ><text>{{ t.icon }}</text
                ><view
                  ><text class="type-name">{{ t.name }}</text
                  ><text class="tiny muted">{{ t.desc }}</text></view
                ></view
              ></view
            ><view class="form"
              ><text class="label">这次吃哪一餐？</text
              ><view class="segmented"
                ><text
                  :class="{ active: gForm.meal_type === 'lunch' }"
                  @click="
                    gForm.meal_type = 'lunch';
                    gForm.time = '11:30';
                  "
                  >☀ 午餐</text
                ><text
                  :class="{ active: gForm.meal_type === 'dinner' }"
                  @click="
                    gForm.meal_type = 'dinner';
                    gForm.time = '18:30';
                  "
                  >☾ 晚餐</text
                ></view
              ><text class="label">聚餐名称 *</text
              ><input
                class="input"
                v-model="gForm.name"
                placeholder="例如：周末来我家吃饭"
                maxlength="60"
              /><view class="schedule-card"
                ><view class="schedule-heading"
                  ><text class="schedule-icon meal">🍲</text
                  ><view class="grow"
                    ><text class="schedule-title">聚餐开饭</text
                    ><text class="tiny muted"
                      >大家见面、正式开饭的时间</text
                    ></view
                  ></view
                ><view class="two-cols"
                  ><view
                    ><text class="label">聚餐日期 *</text
                    ><view class="date-select" @click="openCalendar('meal')"
                      ><text>▦</text><text>{{ gForm.date }}</text
                      ><text class="grow right">›</text></view
                    ></view
                  ><view
                    ><text class="label">开饭时间 *</text
                    ><view class="chip-row"
                      ><text
                        class="chip"
                        @click="
                          gForm.time = '11:30';
                          gForm.meal_type = 'lunch';
                        "
                        >午餐 11:30</text
                      ><text
                        class="chip"
                        @click="
                          gForm.time = '18:30';
                          gForm.meal_type = 'dinner';
                        "
                        >晚餐 18:30</text
                      ></view
                    ><view
                      class="input"
                      @click="
                        calendarTarget = 'meal';
                        modal = 'time';
                      "
                      >{{ gForm.time }} · 自定义 ⌄</view
                    ></view
                  ></view
                ></view
              ><view class="schedule-card order"
                ><view class="schedule-heading"
                  ><text class="schedule-icon">✓</text
                  ><view class="grow"
                    ><text class="schedule-title">点餐截止</text
                    ><text class="tiny muted"
                      >到这个时间前，大家都可以选择想吃的菜</text
                    ></view
                  ></view
                ><view class="two-cols"
                  ><view
                    ><text class="label">截止日期 *</text
                    ><view class="date-select" @click="openCalendar('order')"
                      ><text>▦</text><text>{{ gForm.order_date }}</text
                      ><text class="grow right">›</text></view
                    ></view
                  ><view
                    ><text class="label">截止时间 *</text
                    ><view
                      class="input"
                      @click="
                        calendarTarget = 'order';
                        modal = 'time';
                      "
                      >{{ gForm.order_time }} ⌄</view
                    ></view
                  ></view
                ><text class="schedule-tip"
                  >建议在开饭前 1～2 小时截止，方便主人确认菜单和采购</text
                ></view
              ><text class="label">相聚地点</text
              ><input
                class="input"
                v-model="gForm.location"
                placeholder="我们家"
              /><text class="label">参与的家人</text
              ><view class="chip-row"
                ><text
                  v-for="p in s.family?.people"
                  :key="p.id"
                  class="chip"
                  :class="{ chosen: gForm.member_ids.includes(p.id) }"
                  @click="toggle(gForm.member_ids, p.id)"
                  >{{ p.nickname }}</text
                ></view
              ><view v-if="gForm.type === 'birthday'" class="birthday-fields"
                ><text class="label">今天的寿星</text
                ><input
                  class="input"
                  v-model="gForm.birthday_person"
                  placeholder="妈妈" /><text class="label">生日日期</text
                ><picker
                  mode="date"
                  @change="gForm.birthday_date = eventValue($event)"
                  ><view class="input">{{ gForm.birthday_date }}</view></picker
                ><view class="row between"
                  ><text>准备生日蛋糕</text
                  ><switch
                    color="#FF7F73"
                    :checked="gForm.cake"
                    @change="gForm.cake = eventValue($event)" /></view
                ><input
                  v-if="gForm.cake"
                  class="input"
                  v-model="gForm.cake_note"
                  placeholder="蛋糕口味、尺寸或其他心愿" /><text class="label"
                  >想对寿星说</text
                ><input class="input" v-model="gForm.blessing" /></view
              ><view v-if="gForm.type === 'festival'"
                ><text class="label">一起过个节</text
                ><picker
                  :range="[
                    '春节',
                    '元宵',
                    '端午',
                    '中秋',
                    '国庆',
                    '圣诞',
                    '跨年',
                    '其他',
                  ]"
                  @change="
                    gForm.festival = [
                      '春节',
                      '元宵',
                      '端午',
                      '中秋',
                      '国庆',
                      '圣诞',
                      '跨年',
                      '其他',
                    ][Number(eventValue($event))]
                  "
                  ><view class="input">{{ gForm.festival }} ⌄</view></picker
                ></view
              ><view v-if="gForm.type === 'friend'" class="row between"
                ><text>允许朋友继续邀请朋友</text
                ><switch
                  color="#35A65A"
                  :checked="gForm.allow_invites"
                  @change="gForm.allow_invites = eventValue($event)" /></view
              ><text class="label">留一句话</text
              ><textarea
                class="input textarea"
                v-model="gForm.description"
                placeholder="带上好心情，其他的交给我。"
                maxlength="1000"
              /><view class="section-heading"
                ><text class="section-title">选择可点的菜</text
                ><text class="tiny green"
                  >已选 {{ gForm.dish_ids.length }} 道</text
                ></view
              ><view class="mini-dish-list"
                ><view
                  v-for="d in s.dishes"
                  :key="d.id"
                  class="selection-row"
                  @click="toggle(gForm.dish_ids, d.id)"
                  ><image :src="d.image" mode="aspectFill" /><text
                    class="grow"
                    >{{ d.name }}</text
                  ><text
                    class="check"
                    :class="{ checked: gForm.dish_ids.includes(d.id) }"
                    >{{ gForm.dish_ids.includes(d.id) ? "✓" : "" }}</text
                  ></view
                ></view
              ><EmptyState
                v-if="!s.dishes.length"
                title="先添加一道拿手菜吧"
              /><button
                class="primary"
                :disabled="s.busy || !gForm.dish_ids.length"
                :loading="s.busy"
                @click="saveGathering"
              >
                {{ editingGathering ? "保存聚餐修改" : "创建聚餐，一起点菜 →" }}
              </button></view
            ></view
          >
          <view
            v-else-if="page === 'result' && current"
            class="page result-page"
          >
            <view class="result-hero"
              ><text class="result-icon">✓</text
              ><text class="eyebrow">{{
                current.status === "completed"
                  ? "这一餐，记下来啦"
                  : "大家的喜欢，都在这一餐"
              }}</text
              ><text class="result-title"
                >{{ mealLabel(current) }}，就吃这些</text
              ><text class="muted"
                >{{ current.date }} · {{ current.members.length }} 人参与</text
              ><text class="tiny muted"
                >{{ current.name }} · {{ confirmer }}确认菜单</text
              ></view
            >
            <view class="section-heading"
              ><text class="section-title"
                >已选 {{ finalDishes.length }} 道菜</text
              ><text class="pill">{{ mealLabel(current) }}</text></view
            >
            <view v-for="d in finalDishes" :key="d.id" class="result-dish"
              ><image
                :src="d.image"
                mode="aspectFill"
                @click="openDish(d)"
              /><view class="grow"
                ><text class="card-title" @click="openDish(d)">{{
                  d.name
                }}</text
                ><view v-if="orderPeople(d.id).length" class="result-voters"
                  ><view class="avatar-stack"
                    ><view
                      v-for="p in orderPeople(d.id)"
                      :key="p.id"
                      class="avatar"
                      ><image
                        v-if="p.avatar_url"
                        :src="p.avatar_url"
                        mode="aspectFill"
                      /><text v-else>{{ p.nickname.slice(0, 1) }}</text></view
                    ></view
                  ><text class="tiny"
                    >{{
                      orderPeople(d.id)
                        .map((p) => p.nickname)
                        .join("、")
                    }}
                    点的</text
                  ></view
                ><text v-else class="tiny muted"
                  >{{ confirmer }} 选入菜单</text
                ></view
              ></view
            >
            <view class="action-stack"
              ><button v-if="current.status === 'confirmed'" class="primary" :disabled="s.busy" @click="completeMeal">这餐做好了 · 标记完成</button
              ><button class="secondary" @click="backToHistory">
                返回点餐历史</button
              ><button v-if="s.family" class="secondary" @click="repeatMeal">这顿再吃一次 · 选择新日期</button
              ><button
                v-if="isCreator && current.status === 'confirmed'"
                class="secondary"
                @click="go('final')"
              >
                调整这餐菜单
              </button></view
            >
            <view v-if="current.status === 'confirmed'" class="result-optional"
              ><button class="text-button" @click="resultTools = !resultTools">
                采购与库存（可选） {{ resultTools ? "⌃" : "⌄" }}</button
              ><view v-if="resultTools" class="action-stack"
                ><button class="secondary" @click="openShopping">
                  查看缺少的食材</button
                ><button
                  v-if="isCreator"
                  class="text-button"
                  @click="finishMeal"
                  :disabled="s.busy"
                >
                  今天做了 · 更新库存
                </button></view
              ></view
            >
          </view>
          <view
            v-else-if="page === 'gathering' && current"
            class="page"
            :class="{ 'birthday-page': current.type === 'birthday' }"
            ><view class="gathering-title-row"
              ><text class="detail-title"
                >{{ current.type === "birthday" ? "🎂 " : ""
                }}{{ current.name }}</text
              ><text class="pill">{{
                types.find((t) => t.id === current?.type)?.name
              }}</text></view
            ><view class="detail-schedule"
              ><view
                ><text class="tiny muted">聚餐开饭</text
                ><text>🍲 {{ current.date }}</text></view
              ><view
                ><text class="tiny muted">点餐截止</text
                ><text>✓ {{ current.order_deadline || "未设置" }}</text></view
              ></view
            ><text class="meta">⌾ {{ current.location }}</text
            ><text v-if="current.description" class="description muted">{{
              current.description
            }}</text
            ><view v-if="current.type === 'birthday'" class="birthday-hero"
              ><text class="birthday-wish"
                >{{ current.birthday_person }}，生日快乐！</text
              ><text class="cake-art">🎂</text
              ><text>{{ current.blessing }}</text
              ><text class="tiny muted">{{
                current.cake
                  ? "蛋糕心愿：" + (current.cake_note || "甜甜的祝福已准备好")
                  : "把祝福放进这一餐"
              }}</text></view
            ><view v-if="current.type === 'festival'" class="festival-banner"
              >🏮 {{ current.festival }}团圆 · 有你才是好时节</view
            ><view class="member-strip"
              ><view class="avatar-stack"
                ><view
                  v-for="(p, i) in current.people?.slice(0, 5)"
                  :key="p.id"
                  class="avatar"
                  :class="'avatar-' + i"
                  ><image
                    v-if="p.avatar_url"
                    :src="p.avatar_url"
                    mode="aspectFill"
                  /><text v-else>{{ p.nickname.slice(0, 1) }}</text></view
                ></view
              ><text class="tiny muted grow"
                >{{ current.members.length }} 人参与</text
              ><button
                v-if="
                  current.invite &&
                  current.type !== 'daily' &&
                  !['completed', 'cancelled'].includes(current.status)
                "
                class="invite-button"
                @click="share()"
              >
                ＋ 邀请
              </button></view
            ><view class="segmented"
              ><text
                v-for="t in current.type === 'daily'
                  ? ['菜品', '成员']
                  : ['菜品', '成员', '留言']"
                :key="t"
                :class="{ active: gTab === t }"
                @click="switchGTab(t)"
                >{{ t }}</text
              ></view
            ><view class="fresh-tip">{{ statusText(current) }}</view
            ><view
              v-if="
                current.people?.some((p) => preferenceText(p) !== '暂无忌口')
              "
              class="warning"
              ><text>⚠ 本次点菜需要注意</text
              ><view v-for="p in current.people" :key="p.id"
                >{{ p.nickname }}：{{ preferenceText(p) }}</view
              ></view
            ><template v-if="gTab === '菜品'"
              ><view class="response-panel"><text class="section-title">这餐谁来吃？</text><text class="tiny muted">{{ chefName(current) }} 主厨 · {{ responseProgress(current) }}</text><view class="response-members"><text v-for="p in current.people" :key="p.id" class="chip">{{ p.nickname }} · {{ responseLabel(current,p.id) }}</text></view><view v-if="ballotOpen" class="action-stack"><button v-if="current.responses?.[s.user!.id] !== 'submitted'" class="primary" :disabled="s.busy" @click="respondMeal('submitted')">我选好了</button><button v-if="current.responses?.[s.user!.id] && current.responses[s.user!.id] !== 'pending'" class="secondary" :disabled="s.busy" @click="respondMeal('pending')">重新选择</button><button v-if="current.responses?.[s.user!.id] !== 'skipped'" class="text-button" :disabled="s.busy" @click="respondMeal('skipped')">这餐不参加</button></view><text v-if="current.responses?.[s.user!.id] === 'submitted'" class="tiny muted">已告知主厨；再改选菜后，需要重新提交。</text></view
              ><view class="section-heading"
                ><text class="section-title">{{
                  current.status === "confirmed" ? "今晚就吃这些" : "大家想吃"
                }}</text
                ><button
                  class="text-button"
                  @click="
                    s.run(async () => {
                      await loadGathering(current!.id);
                      toast('已更新大家的心愿');
                    })
                  "
                >
                  ⟳ 刷新心愿
                </button></view
              ><view class="card ranking"
                ><view
                  v-for="(d, i) in ranked.filter(
                    (d) =>
                      !['confirmed', 'completed'].includes(current!.status) ||
                      current!.final_ids.includes(d.id),
                  )"
                  :key="d.id"
                  class="rank-row"
                  ><text class="rank-number" :class="{ top: i < 3 }">{{
                    i + 1
                  }}</text
                  ><image
                    :src="d.image"
                    mode="aspectFill"
                    @click="openDish(d)"
                  /><view class="grow" @click="openDish(d)"
                    ><text>{{ d.name }}</text
                    ><text
                      v-for="w in conflicts.filter((w) => w.did === d.id)"
                      :key="w.message"
                      class="tiny red"
                      >{{ w.severity === "allergy" ? "🚫" : "⚠" }}
                      {{ w.message }}</text
                    ></view
                  ><text
                    class="rank-vote"
                    :class="{ voted: voted(d.id), 'interaction-pending': s.busy }"
                    @click="
                      current.status === 'voting'
                        ? vote(d)
                        : toast('菜单已经确定')
                    "
                    >{{ voted(d.id) ? "♥" : "♡" }}
                    <text>{{ count(d.id) }}人想吃</text></text
                  ></view
                ></view
              ><view class="action-stack"
                ><button
                  v-if="
                    isCreator &&
                    !['completed', 'cancelled'].includes(current.status)
                  "
                  class="primary"
                  :disabled="s.busy"
                  @click="
                    current.status === 'confirmed' ? go('result') : prepareFinal()
                  "
                >
                  {{
                    current.status === "confirmed"
                      ? "查看点餐结果"
                      : "主厨确认全家菜单"
                  }}</button
                ><button
                  v-if="isCreator && current.status === 'voting'"
                  class="text-button"
                  @click="editGathering"
                >
                  编辑聚餐信息与可点菜品</button
                ><button
                  v-if="current.status === 'voting'"
                  class="secondary"
                  @click="go('menu')"
                >
                  继续挑选想吃的菜</button
                ><button
                  v-if="isCreator && current.status === 'confirmed'"
                  class="text-button"
                  @click="go('final')"
                >
                  调整最终菜单
                </button></view
              ><button
                v-if="isCreator && current.status === 'confirmed'"
                class="primary"
                @click="finishMeal"
                :disabled="s.busy"
              >
                今天做了 · 更新库存</button
              ><button
                v-if="
                  isCreator && ['voting', 'confirmed'].includes(current.status)
                "
                class="text-button"
                @click="cancelMeal"
              >
                取消本次点餐
              </button></template
            ><template v-if="gTab === '成员'"
              ><view v-for="p in current.people" :key="p.id" class="member-row"
                ><view class="avatar"
                  ><image
                    v-if="p.avatar_url"
                    :src="p.avatar_url"
                    mode="aspectFill"
                  /><text v-else>{{ p.nickname.slice(0, 1) }}</text></view
                ><view class="grow"
                  ><text
                    >{{ p.nickname }}
                    <text v-if="p.id === current.creator_id" class="pill"
                      >主人</text
                    ></text
                  ><text class="tiny muted">{{ preferenceText(p) }}</text></view
                ></view
              ><button class="secondary" @click="editProfile">
                填写我的忌口
              </button></template
            ><template v-if="gTab === '留言'"
              ><EmptyState
                v-if="!messages.length"
                icon="💬"
                title="开饭前，聊两句"
                description="想吃什么、要带什么，都可以留在这里。"
              /><view v-for="m in messages" :key="m.id" class="message-card"
                ><text class="green tiny">{{ m.nickname }}</text
                ><text>{{ m.content }}</text></view
              ><textarea
                class="input textarea"
                v-model="message"
                maxlength="500"
                placeholder="想和大家说些什么？"
              /><button
                class="primary"
                @click="sendMessage"
                :disabled="!message.trim() || s.busy"
              >
                留下这句话
              </button></template
            ></view
          >
          <view v-else-if="page === 'final' && current" class="page"
            ><text class="section-sub"
              >选刚刚好的分量，把大家的喜欢端上桌。</text
            ><view v-if="current.status === 'confirmed'" class="warning"
              >调整前会展示变化；不变的条目保留已购状态，用量变化请核对原购量与新需量。</view
            ><view v-if="allergyWarnings.length" class="warning"
              >⚠ 请照顾家人的忌口：{{ allergyWarnings.join("；") }}</view
            ><view class="card"
              ><view
                v-for="d in ranked"
                :key="d.id"
                class="selection-row"
                @click="toggle(finalIds, d.id)"
                ><image :src="d.image" mode="aspectFill" /><view class="grow"
                  ><text>{{ d.name }}</text
                  ><text class="tiny muted"
                    >{{ count(d.id) }}人想吃 · {{ d.cook_time }}分钟</text
                  ></view
                ><text
                  class="check"
                  :class="{ checked: finalIds.includes(d.id) }"
                  >{{ finalIds.includes(d.id) ? "✓" : "" }}</text
                ></view
              ></view
            ><text class="fresh-tip"
              >确认后即可查看这餐菜单，以及每道菜是谁点的。</text>
            <view class="row"><text>用餐份数</text><input class="input final-servings" type="number" v-model.number="finalServings" /></view>
            <button class="text-button" @click="s.run(async()=>{await loadGathering(current!.id);toast('已刷新，请重新核对选菜');})">刷新菜单版本</button
            ><button
              class="primary"
              :loading="s.busy"
              :disabled="!finalIds.length || s.busy"
              @click="confirmMenu"
            >
              确定 {{ finalIds.length }} 道菜 · 查看点餐结果
            </button></view
          >
          <view v-else-if="page === 'shopping'" class="page"
            ><text class="section-sub"
              >{{ current?.name }} · 把缺少的美味带回家</text
            ><view class="segmented shopping-tabs"
              ><text
                :class="{ active: shopTab === '待购买' }"
                @click="shopTab = '待购买'"
                >待购买 ({{
                  shopping.filter((i) => i.quantity > 0 && !i.complete).length
                }})</text
              ><text
                :class="{ active: shopTab === '家里已有' }"
                @click="shopTab = '家里已有'"
                >家里已有 ({{
                  shopping.filter((i) => i.quantity === 0 && !i.removed_from_menu && !i.needs_review).length
                }})</text
              ></view
            ><view
              v-for="i in shoppingVisible"
              :key="i.id"
              class="shopping-row"
              :class="{ completed: i.complete && !i.needs_review }"
              @click="i.quantity > 0 || i.removed_from_menu || i.needs_review ? checkItem(i) : undefined"
              ><text
                class="check"
                :class="{ checked: i.complete || i.quantity === 0 }"
                >{{ i.complete || i.quantity === 0 ? "✓" : "" }}</text
              ><view class="grow"
                ><text>{{ i.name }}</text
                ><text class="tiny muted"
                  >{{ i.complete ? (i.purchased_quantity ?? i.quantity) : (i.quantity || i.required) }}{{ i.unit }}</text>
                <text v-if="i.unit_warning" class="tiny red">{{ i.unit_warning }}</text>
                <text v-if="i.needs_review" class="tiny red">原已购 {{ i.purchased_quantity }}{{ i.unit }}，新需采购 {{ i.quantity }}{{ i.unit }} · 点此核对差额</text>
                <text v-if="i.removed_from_menu" class="tiny muted">已移出菜单，保留已购食材</text
                ></view
              ><text class="tiny muted">{{
                i.stocked ? "已入库" : i.needs_review ? "待核对" : i.complete
                  ? "已购买"
                  : i.quantity === 0 ? "库存充足" : "需 " + i.required + i.unit
              }}</text></view
            ><EmptyState
              v-if="!shoppingVisible.length"
              icon="🧺"
              title="食材刚刚好"
              description="这里没有需要处理的食材。"
            /><view class="action-stack"
              ><button
                v-if="current?.status === 'confirmed'"
                class="primary"
                @click="stockPurchased"
                :disabled="s.busy"
                :loading="s.busy"
              >
                已购食材加入冰箱</button
              ><button class="secondary" @click="openShopping">
                刷新家人的采购进度</button
              ><button class="text-button" @click="shareShopping">
                ↗ 分享采购清单</button
              ><button
                v-if="
                  current?.status === 'confirmed' &&
                  shopTab === '待购买' &&
                  s.user.family_id
                "
                class="secondary"
                @click="allDone"
                :disabled="s.busy"
              >
                ✓ 全部采购完成</button
              ><text class="section-title">常备食材补货</text
              ><view
                v-for="i in supplies"
                :key="i.id"
                class="shopping-row"
                @click="checkSupply(i)"
                ><text class="check" :class="{ checked: i.complete }">{{
                  i.complete ? "✓" : ""
                }}</text
                ><text>{{ i.name }} · {{ i.quantity }}{{ i.unit }}</text></view
              ><text v-if="!supplies.length" class="muted"
                >冰箱里的低库存食材，可以一键加入这里。</text
              ><button
                v-if="supplies.some((i) => i.complete)"
                class="secondary"
                @click="stockSupplies"
              >
                已购补货加入冰箱
              </button></view
            ></view
          >
          <view v-else-if="page === 'family'" class="page"
            ><view class="family-banner"
              ><text>🏡</text
              ><text class="detail-title">{{
                s.family?.name || "还没有家庭"
              }}</text
              ><text class="muted">一屋人，一桌饭，一辈子的牵挂。</text></view
            ><view v-for="p in s.family?.people" :key="p.id" class="member-row"
              ><view class="avatar"
                ><image
                  v-if="p.avatar_url"
                  :src="p.avatar_url"
                  mode="aspectFill"
                /><text v-else>{{ p.nickname.slice(0, 1) }}</text></view
              ><view class="grow"
                ><text>{{ p.nickname }} {{ p.role || "" }}</text
                ><text class="tiny muted">{{ preferenceText(p) }}</text
                ><text class="tiny muted">{{
                  s.family?.owner_id === p.id ? "家庭管理员" : "家庭成员"
                }}</text></view
              ><template v-if="s.isOwner && p.id !== s.user.id"
                ><text class="tiny green" @click="memberAction(p.id, true)"
                  >设为管理员</text
                ><text class="tiny red" @click="memberAction(p.id)"
                  >移除</text
                ></template
              ></view
            ><button v-if="s.family" class="primary" @click="share('family')">
              ＋ 邀请家人，一起好好吃饭
            </button></view
          >
          <view v-else-if="page === 'profile'" class="page"
            ><view class="profile-hero"
              ><view class="profile-avatar" @click="chooseAvatar"
                ><image
                  v-if="s.user.avatar_url"
                  :src="s.user.avatar_url"
                  mode="aspectFill"
                /><text v-else>{{ s.user.nickname.slice(0, 1) }}</text></view
              ><text v-if="s.user.phone" class="tiny muted">{{
                s.user.phone
              }}</text
              ><text class="detail-title">{{ s.user.nickname }}</text
              ><text class="muted">好好吃饭，慢慢生活。</text
              ><text class="profile-edit" @click="editProfile"
                >编辑个人资料 ↗</text
              ></view
            ><view class="card profile-links"
              ><view
                v-for="link in [
                  ['family', '⌂', '我的家庭'],
                  ['gatherings', '♧', '点菜与历史菜单'],
                  ['recipe', '▤', '我的菜谱'],
                  ['favorites', '♥', '爱吃收藏与点菜记录'],
                  ['shopping', '▢', '我的采购清单'],
                ]"
                :key="link[0]"
                @click="link[0] === 'shopping' ? openShopping() : go(link[0])"
                ><text class="green">{{ link[1] }}</text
                ><text class="grow">{{ link[2] }}</text
                ><text class="muted">›</text></view
              ></view
            ><view class="card profile-links"
              ><view @click="editProfile"
                ><text>🌿</text><text class="grow">我的口味与忌口</text
                ><text class="muted">›</text></view
              ><view @click="modal = 'join'"
                ><text>💌</text><text class="grow">接受邀请</text
                ><text class="muted">›</text></view
              ><view @click="showAbout"
                ><text>♡</text><text class="grow">关于一起吃饭</text
                ><text class="muted">›</text></view
              ></view
            ><button
              class="text-button logout"
              @click="
                s.logout();
                current = null;
                go('home');
              "
            >
              退出登录</button
            ><text class="home-footer">一起吃饭 v3.0 · 日子有滋有味</text></view
          >
        </template>
        <BottomNav
          :model-value="rootPages.includes(page) ? page : ''"
          @update:model-value="go"
        />
      </view>
      <view v-if="modal" class="modal-overlay" @click.self="modal = ''"
        ><view class="modal-panel"
          ><view class="row between modal-heading"
            ><text class="section-title">{{ modalTitle }}</text
            ><text class="close" @click="modal = ''">×</text></view
          ><scroll-view scroll-y class="modal-scroll">
            <view v-if="modal === 'mealPicker'" class="action-stack">
              <text class="muted">选定餐次后才会投票；关闭不会创建餐次。</text>
              <button v-for="g in selectableMeals" :key="g.id" class="secondary meal-choice" @click="selectMeal(g)">{{ g.date }} · {{ mealLabel(g) }} · {{ g.name }}</button>
              <text v-if="!selectableMeals.length" class="muted">暂无可点餐次</text>
              <button class="primary" @click="modal='';beginCreate()">新建一餐</button>
            </view>
            <view v-if="modal === 'stockPlacement'" class="action-stack">
              <text class="muted">新食材或存放设置有分歧，请确认一次；之后自动沿用。</text>
              <view v-for="p in placements.filter(p=>p.needs_choice)" :key="p.name" class="placement-row"><text>{{ p.name }}</text>
                <picker :range="rules.categories" @change="p.category=rules.categories[Number(eventValue($event))]"><view class="input">{{ p.category || '选择分类' }}</view></picker>
                <picker :range="rules.storage" @change="p.storage_type=rules.storage[Number(eventValue($event))]"><view class="input">{{ p.storage_type || '选择存放位置' }}</view></picker>
              </view>
              <button class="primary" :disabled="s.busy" @click="s.run(executeStock)">确认位置并入库</button>
            </view>
            <view v-if="modal === 'time'" class="chip-row"
              ><button
                v-for="slot in timeSlots"
                :key="slot"
                class="chip"
                @click="
                  calendarTarget === 'meal'
                    ? (gForm.time = slot)
                    : (gForm.order_time = slot);
                  modal = '';
                "
              >
                {{ slot }}
              </button></view
            >
            <view v-if="modal === 'week'"
              ><view
                v-for="d in s.dishes"
                :key="d.id"
                class="selection-row"
                @click="toggle(weekDays[selectedWeekDay], d.id)"
                ><image :src="d.image" mode="aspectFill" /><text class="grow">{{
                  d.name
                }}</text
                ><text
                  class="check"
                  :class="{
                    checked: weekDays[selectedWeekDay]?.includes(d.id),
                  }"
                  >{{
                    weekDays[selectedWeekDay]?.includes(d.id) ? "✓" : ""
                  }}</text
                ></view
              ><button class="primary" @click="saveWeek">
                保存这一天
              </button></view
            >
            <CalendarPicker
              v-if="modal === 'calendar'"
              :model-value="
                calendarTarget === 'meal' ? gForm.date : gForm.order_date
              "
              :min="today()"
              @select="chooseCalendar"
            />
            <view v-if="modal === 'fridge'" class="form"
              ><text class="label">食材名称 *</text
              ><input
                class="input"
                v-model="fForm.name"
                placeholder="例如：西红柿"
              /><view class="two-cols"
                ><view
                  ><text class="label">数量 *</text
                  ><input
                    class="input"
                    type="digit"
                    v-model="fForm.quantity" /></view
                ><view
                  ><text class="label">单位 *</text
                  ><picker
                    :range="[
                      '个',
                      'g',
                      'kg',
                      'ml',
                      '瓶',
                      '颗',
                      '根',
                      '把',
                      '瓣',
                      '袋',
                      '盒',
                      '条',
                    ]"
                    @change="
                      fForm.unit = [
                        '个',
                        'g',
                        'kg',
                        'ml',
                        '瓶',
                        '颗',
                        '根',
                        '把',
                        '瓣',
                        '袋',
                        '盒',
                        '条',
                      ][Number(eventValue($event))]
                    "
                    ><view class="input">{{ fForm.unit }} ⌄</view></picker
                  ></view
                ></view
              ><view class="two-cols"
                ><view
                  ><text class="label">分类</text
                  ><picker
                    :range="['蔬菜', '肉类', '水果', '蛋奶', '饮料', '调料']"
                    @change="
                      fForm.category = [
                        '蔬菜',
                        '肉类',
                        '水果',
                        '蛋奶',
                        '饮料',
                        '调料',
                      ][Number(eventValue($event))];
                      fForm.emoji = ['🥬', '🥩', '🍎', '🥚', '🥤', '🧂'][
                        Number(eventValue($event))
                      ];
                    "
                    ><view class="input">{{ fForm.category }} ⌄</view></picker
                  ></view
                ><view
                  ><text class="label">存放位置</text
                  ><picker
                    :range="['冷藏', '冷冻', '常温']"
                    @change="
                      fForm.storage_type = ['冷藏', '冷冻', '常温'][
                        Number(eventValue($event))
                      ]
                    "
                    ><view class="input"
                      >{{ fForm.storage_type }} ⌄</view
                    ></picker
                  ></view
                ></view
              ><text class="label">常备最低数量（0 表示不提醒）</text
              ><input class="input" type="digit" v-model="fForm.minimum" /><text
                class="label"
                >购买日期</text
              ><picker
                mode="date"
                @change="fForm.purchase_date = eventValue($event)"
                ><view class="input">{{ fForm.purchase_date }}</view></picker
              ><text class="label">到期日期（可选）</text
              ><picker
                mode="date"
                @change="fForm.expire_date = eventValue($event)"
                ><view class="input"
                  >{{ fForm.expire_date || "选择到期日期" }} ⌄</view
                ></picker
              ><text
                v-if="fForm.expire_date"
                class="tiny green"
                @click="fForm.expire_date = ''"
                >清除到期日期</text
              ><input
                class="input"
                v-model="fForm.note"
                placeholder="备注：品牌、保存方式等"
              /><button class="primary" :loading="s.busy" @click="saveFridge">
                保存食材</button
              ><button
                v-if="editing"
                class="text-button red"
                @click="removeFridge"
              >
                已用完 / 移除食材
              </button></view
            >
            <view v-if="modal === 'recipe'" class="form"
              ><text class="label">菜品名称 *</text
              ><input
                class="input"
                v-model="dForm.name"
                placeholder="我的拿手菜"
              /><text class="label">封面</text
              ><view class="upload-cover" @click="chooseDishImage"
                ><image :src="dForm.image" mode="aspectFill" />
                <view
                  ><text>📷 从相册或相机上传</text
                  ><text class="tiny muted"
                    >JPG、PNG、WebP，最大 5MB</text
                  ></view
                >
                <text class="grow right">›</text></view
              ><view class="cover-picker"
                ><image
                  v-for="img in [
                    'tomato',
                    'pork',
                    'wings',
                    'lettuce',
                    'fish',
                    'soup',
                  ]"
                  :key="img"
                  :src="'/static/food/' + img + '.jpg'"
                  mode="aspectFill"
                  :class="{ chosen: dForm.image.includes(img) }"
                  @click="dForm.image = '/static/food/' + img + '.jpg'" /></view
              ><text class="label">或使用 HTTPS 图片地址</text
              ><input class="input" v-model="dForm.image" /><view
                class="two-cols"
                ><picker
                  :range="['荤菜', '素菜', '汤', '主食', '甜品', '饮料']"
                  @change="
                    dForm.category = [
                      '荤菜',
                      '素菜',
                      '汤',
                      '主食',
                      '甜品',
                      '饮料',
                    ][Number(eventValue($event))]
                  "
                  ><view class="input">{{ dForm.category }} ⌄</view></picker
                ><input
                  class="input"
                  type="number"
                  v-model="dForm.cook_time"
                  placeholder="烹饪分钟" /></view
              ><input
                class="input"
                v-model="dForm.taste"
                placeholder="口味，如：酸甜 · 家常"
              /><view class="chip-row"
                ><text
                  v-for="tag in householdTags"
                  :key="tag"
                  class="chip"
                  :class="{ chosen: recipeTags.includes(tag) }"
                  @click="toggle(recipeTags, tag)"
                  >{{ tag }}</text
                ></view
              ><picker
                :range="['不辣', '辣']"
                @change="
                  dForm.spicy_level = Number(eventValue($event)) ? '辣' : '不辣'
                "
                ><view class="input">{{ dForm.spicy_level }} ⌄</view></picker
              ><text class="label">默认几人份</text
              ><input
                class="input"
                type="number"
                v-model="dForm.servings"
              /><text class="label">所需食材 *</text
              ><view
                v-for="(row, index) in ingredientRows"
                :key="index"
                class="ingredient-editor"
                ><input
                  class="input"
                  v-model="row.name"
                  placeholder="食材名称"
                /><view class="row"
                  ><input
                    class="input grow"
                    type="digit"
                    v-model="row.quantity"
                    placeholder="数量"
                  /><input
                    class="input grow"
                    v-model="row.unit"
                    placeholder="单位"
                  /><button
                    class="text-button"
                    @click="ingredientRows.splice(index, 1)"
                  >
                    移除
                  </button></view
                ></view
              ><button
                class="secondary"
                @click="
                  ingredientRows.push({
                    name: '',
                    quantity: 1,
                    unit: '个',
                    emoji: '🥗',
                  })
                "
              >
                ＋ 添加食材</button
              ><input
                class="input"
                v-model="dForm.allergens"
                placeholder="过敏原，用顿号分隔，如：花生、海鲜"
              /><textarea
                class="input textarea"
                v-model="dForm.description"
                placeholder="记下做法和独家小秘诀…"
              /><button class="primary" :loading="s.busy" @click="saveDish">
                保存这道家常味</button
              ><button
                v-if="editing"
                class="text-button red"
                @click="removeDish()"
              >
                删除菜谱
              </button></view
            >
            <view v-if="modal === 'share'" class="form"
              ><view class="share-art">💌</view
              ><text class="share-content" selectable>{{ shareText }}</text
              ><button class="primary" @click="copy">复制邀请 / 清单</button
              ><!-- #ifdef MP-WEIXIN --><button
                class="secondary"
                open-type="share"
              >
                发送给微信好友</button
              ><!-- #endif --></view
            >
            <view v-if="modal === 'profile'" class="form"
              ><text class="label">家庭身份</text
              ><input
                class="input"
                v-model="familyRole"
                placeholder="如：妈妈、爸爸"
              /><text class="label">🚫 过敏（用顿号分隔）</text
              ><input
                class="input"
                v-model="allergies"
                placeholder="花生、海鲜、牛奶"
              /><text class="label">⚠ 不吃</text
              ><input
                class="input"
                v-model="dislikes"
                placeholder="香菜、肥肉"
              /><text class="label">口味</text
              ><input
                class="input"
                v-model="tastes"
                placeholder="不吃辣、少盐、少油"
              /><button class="text-button" @click="profileAvatar = ''">
                恢复默认头像（保存后生效）</button
              ><text class="label">昵称</text
              ><input class="input" v-model="nickname" maxlength="30" /><text
                class="label"
                >口味与忌口</text
              ><view class="chip-row"
                ><text
                  v-for="n in [
                    '不吃辣',
                    '海鲜过敏',
                    '花生过敏',
                    '不吃香菜',
                    '素食',
                    '鸡蛋过敏',
                  ]"
                  :key="n"
                  class="chip"
                  :class="{ chosen: profileNote.includes(n) }"
                  @click="
                    profileNote = profileNote.includes(n)
                      ? profileNote.replace(n, '')
                      : profileNote + ' ' + n
                  "
                  >{{ n }}</text
                ></view
              ><textarea
                class="input textarea"
                v-model="profileNote"
                maxlength="300"
                placeholder="还有什么需要家人留意的？"
              /><button class="primary" @click="saveProfile">
                保存我的偏好
              </button></view
            >
            <view v-if="modal === 'join'" class="form"
              ><input
                class="input"
                v-model="inviteToken"
                placeholder="粘贴邀请口令"
              /><picker
                :range="['聚餐邀请', '家庭邀请']"
                @change="
                  inviteKind =
                    Number(eventValue($event)) === 1 ? 'family' : 'gathering'
                "
                ><view class="input"
                  >{{
                    inviteKind === "family" ? "家庭邀请" : "聚餐邀请"
                  }}
                  ⌄</view
                ></picker
              ><button
                class="primary"
                @click="
                  s.run(async () => {
                    await acceptInvite();
                    modal = '';
                  })
                "
              >
                加入好食光
              </button></view
            >
            <view v-if="modal === 'about'" class="empty"
              ><text class="empty-icon">🍲</text
              ><text class="empty-title">让每一餐，更温暖。</text
              ><text class="muted"
                >一起决定吃什么，记住家人的喜欢。<br />为家庭和熟人相聚而做的轻量点餐工具。</text
              ><text class="tiny muted"
                >前端 v{{ buildInfo.version }} · {{ buildInfo.date }} · {{ buildInfo.commit }}{{ buildInfo.dirty ? " · 含未提交改动" : "" }}<br />后端 {{ serverBuild ? `v${serverBuild.version} · ${serverBuild.date} · ${serverBuild.commit}${serverBuild.dirty ? " · 含未提交改动" : ""}` : '版本未知' }}<br />微信登录与分享需配置小程序环境。</text
              ></view
            >
          </scroll-view></view
        ></view
      >
    </view>
    <view class="desktop-aside"
      ><text class="aside-kicker">THE LITTLE JOYS OF EVERYDAY</text
      ><text class="aside-title">人间烟火，<br />最抚人心。</text
      ><view class="aside-rule" /><text class="aside-copy"
        >不必去远方寻找幸福，<br />家的厨房，就藏着答案。</text
      ><view class="aside-food"
        ><image src="/static/food/pork.jpg" mode="aspectFill" /><text
          >一蔬一饭 · 都是心意</text
        ></view
      ><text class="aside-foot">✳ 新鲜在冰箱，温暖在餐桌</text></view
    >
  </view>
</template>
