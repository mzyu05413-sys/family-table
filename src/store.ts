import { defineStore } from "pinia";
import { api } from "./api";
import type { User, Family, Dish, FridgeItem, Gathering } from "./types";
export const useStore = defineStore("family", {
  state: () => ({
    user: null as User | null,
    family: null as Family | null,
    dishes: [] as Dish[],
    fridge: [] as FridgeItem[],
    gatherings: [] as Gathering[],
    favoriteIds: [] as string[],
    frequencies: {} as Record<string, number>,
    recommendations: [] as {
      did: string;
      reasons: string[];
      cooked_count: number;
      last_cooked: string;
    }[],
    busy: false,
    error: "",
  }),
  getters: { isOwner: (s) => s.user?.id === s.family?.owner_id },
  actions: {
    async load() {
      this.user = await api<User>("/users/me");
      if (
        this.user.auth_kind === "demo" &&
        !uni.getStorageSync("demo_device_key")
      ) {
        const r = await api<{ key: string }>("/auth/device-key");
        await api("/auth/demo-device", "POST", { device_key: r.key });
        uni.setStorageSync("demo_device_key", r.key);
      }
      this.gatherings = await api<Gathering[]>("/gatherings");
      if (this.user.family_id) {
        const [f, d, i, p, r] = await Promise.all([
          api<Family>("/families/current"),
          api<Dish[]>("/dishes"),
          api<FridgeItem[]>("/fridge"),
          api<{ favorite_ids: string[]; frequencies: Record<string, number> }>(
            "/dishes/preferences",
          ),
          api<
            {
              did: string;
              reasons: string[];
              cooked_count: number;
              last_cooked: string;
            }[]
          >("/recommendations"),
        ]);
        this.family = f;
        this.dishes = d;
        this.fridge = i;
        this.favoriteIds = p.favorite_ids;
        this.frequencies = p.frequencies;
        this.recommendations = r;
      }
    },
    async login(nickname: string, demo: boolean, code = "") {
      let deviceKey = uni.getStorageSync("demo_device_key") || "";
      if (demo && !deviceKey) {
        deviceKey = (await api<{ key: string }>("/auth/device-key")).key;
        uni.setStorageSync("demo_device_key", deviceKey);
      }
      const r = await api<{ token: string; user: User }>(
        "/auth/login",
        "POST",
        { nickname, demo, code, device_key: demo ? deviceKey : "" },
      );
      uni.setStorageSync("token", r.token);
      this.user = r.user;
    },
    async run(fn: () => Promise<void>) {
      if (this.busy) return;
      this.busy = true;
      this.error = "";
      try {
        await fn();
      } catch (e) {
        this.error = (e as Error).message;
        uni.showToast({ title: this.error, icon: "none", duration: 3000 });
      } finally {
        this.busy = false;
      }
    },
    logout() {
      uni.removeStorageSync("token");
      this.$reset();
    },
  },
});
export function days(item: FridgeItem) {
  return item.expire_date
    ? Math.round(
        (new Date(item.expire_date + "T00:00:00").getTime() -
          new Date(new Date().toDateString()).getTime()) /
          86400000,
      )
    : 999;
}
export function available(
  stock: FridgeItem[],
  ing: { name: string; unit: string },
) {
  return stock
    .filter((x) => x.name === ing.name && x.unit === ing.unit && days(x) >= 0)
    .reduce((s, x) => s + x.quantity, 0);
}
