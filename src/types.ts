export interface User {
  id: string;
  nickname: string;
  family_id: string | null;
  dietary_note: string;
  avatar_url?: string;
  phone?: string;
  allergies?: string[];
  dislikes?: string[];
  tastes?: string[];
  role?: string;
  auth_kind?: string;
}
export interface Family {
  id: string;
  name: string;
  owner_id: string;
  members: string[];
  people: User[];
  invite: string;
}
export interface Ingredient {
  name: string;
  quantity: number;
  unit: string;
  emoji: string;
}
export interface Dish {
  id: string;
  name: string;
  category: string;
  taste: string;
  cook_time: number;
  image: string;
  difficulty: string;
  spicy_level: string;
  description: string;
  allergens: string[];
  ingredients: Ingredient[];
  servings?: number;
  tags?: string[];
}
export interface FridgeItem extends Ingredient {
  minimum?: number;
  id: string;
  category: string;
  storage_type: string;
  purchase_date: string | null;
  expire_date: string | null;
  note: string;
}
export interface Gathering {
  servings?:number;
  shopping_revision?:number;
  menu_version?:number;
  responses?: Record<string, 'pending' | 'submitted' | 'skipped'>;
  chef_id?: string;
  menu_snapshot?: Dish[];
  meal_type?:'lunch'|'dinner';
  completed_at?: string;
  id: string;
  name: string;
  type: string;
  date: string;
  order_deadline: string;
  location: string;
  description: string;
  creator_id: string;
  members: string[];
  dish_ids: string[];
  final_ids: string[];
  status: string;
  invite?: string;
  allow_invites: boolean;
  birthday_person: string;
  blessing: string;
  cake: boolean;
  cake_note: string;
  festival: string;
  dishes?: Dish[];
  people?: User[];
  votes?: { gid: string; did: string; uid: string }[];
}
export interface ShoppingItem extends Ingredient {
  purchased_quantity?:number;
  needs_review?:boolean;
  removed_from_menu?:boolean;
  unit_warning?:string;
  id: string;
  required: number;
  available: number;
  complete: boolean;
  stocked?: boolean;
}
export interface Message {
  id: string;
  nickname: string;
  content: string;
  created_at: number;
}
