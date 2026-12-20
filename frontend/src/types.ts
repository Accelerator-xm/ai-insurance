export type InsuranceCategory = 'medical' | 'critical_illness' | 'life' | 'accident';

export interface ListResponse<T> {
  items: T[];
}

export interface ApplyProductTarget {
  productId: string;
  planId: string;
  itemId: string;
}

export interface Product {
  id: number;
  name: string;
  clause_name: string;
  category: InsuranceCategory;
  insurer: string;
  image_url: string | null;
  description: string | null;
  min_premium: string | null;
  max_premium: string | null;
  target_group: string | null;
  highlights: string[];
  status: string;
}

export interface UserProfile {
  id: number;
  username: string;
  display_name: string | null;
}

export interface UserSummary extends UserProfile {
  email: string;
}

export interface AuthFormValues {
  username: string;
  email?: string;
  password: string;
}

export interface AuthSession {
  access_token: string;
  user: UserSummary;
}

export interface ChatThread {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ChatMessage {
  id?: string | null;
  role: 'user' | 'assistant';
  content: string;
  additionalInfo?: AdditionalInfo[];
}

export interface HistoryMessage extends Omit<ChatMessage, 'additionalInfo'> {
  additional_info: unknown;
}

export interface ChatHistory {
  thread_id: string;
  messages: HistoryMessage[];
  interrupt: PlanInterrupt | null;
}

export interface PlanDecision {
  action: 'approve' | 'reject';
  confirmation_id: string;
  reject_reason?: string;
}

export type ChatInput = { message: string } | { decision: PlanDecision };

export interface PlanInterrupt {
  confirmation_id: string;
  version: string;
  plan: PlanPreview;
  confirm_info: string;
  action: PlanDecision['action'][];
}

export interface ClauseSource {
  source_id: string;
  clause_name?: string | null;
  document_name?: string | null;
  section_path?: string | string[] | null;
  clause_no?: string | null;
  content?: string | null;
  score?: number | null;
  [key: string]: unknown;
}

export interface AdditionalProduct {
  id?: number | string;
  plan_id?: string | null;
  product_id?: number | string;
  name?: string;
  product_name?: string;
  category?: string;
  image_url?: string | null;
  description?: string | null;
  min_premium?: number | string | null;
  annual_premium_budget?: number | string | null;
  target_group?: string | null;
  highlights?: string[];
  recommendation_reason?: string | null;
  reason?: string | null;
  status?: string | null;
  [key: string]: unknown;
}

export interface AdditionalPolicy {
  id?: string;
  policy_number?: string | null;
  application_no?: string | null;
  status?: string | null;
  effective_at?: string | null;
  expires_at?: string | null;
  holder_name?: string | null;
  insured_name?: string | null;
  insured_id_no_masked?: string | null;
  insured_phone?: string | null;
  coverage_amount?: number | string | null;
  premium_amount?: number | string | null;
  payment_frequency?: string | null;
  product_id?: number | string;
  product?: AdditionalProduct;
  coverage_snapshot?: Record<string, unknown> | null;
  policy_snapshot?: Record<string, unknown> | null;
  [key: string]: unknown;
}

export type AdditionalInfo =
  | { type: 'clause_sources'; sources: ClauseSource[] }
  | { type: 'products'; title: string; products: AdditionalProduct[] }
  | { type: 'policies'; title: string; policies: AdditionalPolicy[] };

export type PricingOption = number | { label: string; value: string | number };

export interface PricingField {
  key: string;
  label: string;
  type: 'integer' | 'money' | 'number' | 'select' | 'plan_select';
  required: boolean;
  min?: number;
  max?: number;
  options?: PricingOption[];
  options_ref?: 'plan_options';
}

export interface PricingTemplate {
  product_id: number;
  scenario: string;
  schema_version: string;
  schema: { title: string; fields: PricingField[]; plan_options: PricingOption[] };
}

export interface Quote {
  quote_id: string;
  product_id: number;
  plan_code: string;
  pricing_mode: string;
  annual_premium: string;
  payment_frequency: string;
  breakdown: Record<string, unknown>[];
  warnings: string[];
  expires_at: string;
}

interface PlanItemBase {
  product_id: number;
  category: InsuranceCategory;
  priority: number;
  recommendation_reason: string | null;
  annual_premium_budget: string | null;
}

export interface PlanItem extends PlanItemBase {
  id: string;
  plan_id: string;
  status: 'uninsured' | 'insured';
  product: Product;
}

interface PlanSummary {
  plan_name: string;
  summary: string | null;
  budget_note: string | null;
  insured_profile: Record<string, unknown>;
  annual_premium_budget: string | null;
}

export interface PlanPreview extends PlanSummary {
  items: Array<PlanItemBase & { product_name: string }>;
}

export interface Plan extends PlanSummary {
  id: string;
  version: number;
  status: 'uninsured' | 'applying' | 'insured';
  items: PlanItem[];
}

export interface Policy extends AdditionalPolicy {
  id: string;
  product_id: number;
  policy_number: string;
}

export interface Claim {
  id: string;
  claim_number: string | null;
  policy: { policy_number: string } | null;
  description: string | null;
  status_message: string;
}

export interface ClaimGuide {
  policy_id: string;
  product_id: number;
  product_name: string;
  steps: { title: string; description: string }[];
  materials: { name: string; required: boolean; remark: string }[];
  notes: string[];
  download_uri: string;
}

export interface Order {
  id: string;
  order_number: string;
  total_premium: string;
  status: 'pending_payment' | 'pending_policy' | 'paid' | 'completed' | 'cancelled';
  items: { product_id: number; plan_code: string; annual_premium: string }[];
}

export interface Account {
  user: UserProfile;
  plans: Plan[];
  policies: Policy[];
  claims: Claim[];
  orders: Order[];
}
