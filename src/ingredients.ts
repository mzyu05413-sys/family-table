import rules from "../backend/ingredient_rules.json";
import type { FridgeItem, Ingredient } from "./types";
export { rules };
export const canonicalName = (name: string) =>
  (rules.aliases as Record<string, string>)[name.trim()] || name.trim();
export function normalized(i: Pick<Ingredient, "name" | "quantity" | "unit">) {
  const [unit, factor] = (
    rules.units as unknown as Record<string, [string, number]>
  )[i.unit] || [i.unit, 1];
  return { name: canonicalName(i.name), unit, quantity: i.quantity * factor };
}
export function sameIngredient(a: Ingredient, b: Ingredient) {
  const x = normalized(a),
    y = normalized(b);
  return x.name === y.name && x.unit === y.unit;
}
export function days(item: Pick<FridgeItem, "expire_date">) {
  if (!item.expire_date) return 999;
  const now = new Date();
  const [y, m, d] = item.expire_date.split("-").map(Number);
  return Math.round(
    (Date.UTC(y, m - 1, d) -
      Date.UTC(now.getFullYear(), now.getMonth(), now.getDate())) /
      86400000,
  );
}
export const usable = (i: FridgeItem) => i.quantity > 0 && days(i) >= 0;
export const expiring = (i: FridgeItem) =>
  usable(i) && !!i.expire_date && days(i) <= 3;
export const expired = (i: FridgeItem) =>
  i.quantity > 0 && !!i.expire_date && days(i) < 0;
export const batchCounts = (stock: FridgeItem[]) => ({
  total: stock.length,
  usable: stock.filter(usable).length,
  expiring: stock.filter(expiring).length,
  expired: stock.filter(expired).length,
});
export function available(
  stock: FridgeItem[],
  ing: Pick<Ingredient, "name" | "quantity" | "unit">,
) {
  const target = normalized(ing);
  const factor = ((rules.units as unknown as Record<string, [string, number]>)[
    ing.unit
  ] || [ing.unit, 1])[1];
  return (
    stock.filter(usable).reduce((sum, i) => {
      const n = normalized(i);
      return (
        sum +
        (n.name === target.name && n.unit === target.unit ? n.quantity : 0)
      );
    }, 0) / factor
  );
}
