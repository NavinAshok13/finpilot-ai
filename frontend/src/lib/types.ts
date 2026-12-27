export interface UserPreferences {
  sms_tracking_enabled: boolean;
  notification_preferences: Record<string, any>;
  daily_budget_settings: Record<string, any>;
  privacy_preferences: Record<string, any>;
}

export interface User {
  id: string;
  full_name: string;
  email: string;
  preferred_currency: string;
  timezone: string;
  financial_month_start: number;
  monthly_income_estimate: string;
  income_frequency: string;
  salary_payment_day: number | null;
  preferred_tracking_method: string;
  onboarding_completed: boolean;
  created_at: string;
  preferences?: UserPreferences | null;
}

export interface Account {
  id: string;
  account_name: string;
  account_type: 'bank' | 'cash' | 'credit_card' | 'savings' | 'other';
  institution_name: string | null;
  account_mask: string | null;
  currency: string;
  opening_balance: string;
  current_balance: string;
  balance_is_verified: boolean;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface Category {
  id: string;
  category_name: string;
  category_type: 'income' | 'expense' | 'financial_activity';
  is_active: boolean;
  is_custom: boolean;
}

export interface Transaction {
  id: string;
  account_id: string;
  account_name: string | null;
  destination_account_id: string | null;
  destination_account_name: string | null;
  transaction_type: string;
  amount: string;
  currency: string;
  transaction_date: string;
  transaction_time: string | null;
  description: string;
  merchant: string | null;
  category_id: string | null;
  category_name: string | null;
  payment_method: string;
  transaction_reference: string | null;
  import_source: string;
  notes: string | null;
  is_pending: boolean;
  needs_review: boolean;
  review_reason: string | null;
  is_recurring: boolean;
  recurring_frequency: string | null;
  created_at: string;
  updated_at: string;
}

export interface TransactionListResponse {
  items: Transaction[];
  total: number;
  page: number;
  page_size: number;
}

export interface ImportPreviewRow {
  row_index: number;
  transaction_date: string | null;
  description: string;
  merchant: string | null;
  amount: string | null;
  transaction_type: string;
  payment_method: string;
  category_id: string | null;
  category_name: string | null;
  transaction_reference: string | null;
  balance_after: string | null;
  is_valid: boolean;
  errors: string[];
  is_duplicate: boolean;
  duplicate_reason: string | null;
  duplicate_match_id: string | null;
  include: boolean;
}

export interface ImportPreviewResponse {
  file_name: string;
  file_type: 'csv' | 'pdf';
  headers: string[];
  suggested_mapping: Record<string, string | null>;
  total_rows: number;
  valid_rows: number;
  invalid_rows: number;
  duplicate_rows: number;
  rows: ImportPreviewRow[];
  warning: string | null;
}

export interface IncomeSource {
  id: string;
  name: string;
  income_type: string;
  expected_amount: string;
  frequency: string;
  expected_date: string | null;
  expected_day: number | null;
  target_account_id: string | null;
  notes: string | null;
  is_active: boolean;
}

export interface Budget {
  id: string;
  budget_month: string;
  total_income: string;
  rent_amount: string;
  utilities_amount: string;
  emi_amount: string;
  subscriptions_amount: string;
  transport_allowance: string;
  grocery_allowance: string;
  total_fixed_commitments: string;
  discretionary_budget: string;
  savings_target: string;
  emergency_reserve_target: string;
  investment_allocation: string;
  reserve_amount: string;
  daily_allowance: string;
  warnings: string[];
  categories: {
    id: string;
    category_id: string;
    category_name: string | null;
    planned_amount: string;
    spent_amount: string;
  }[];
  updated_at: string;
}

export interface RecurringPayment {
  id: string;
  account_id: string | null;
  category_id: string | null;
  category_name: string | null;
  merchant: string;
  expected_amount: string;
  frequency: string;
  next_due_date: string;
  last_paid_date: string | null;
  status: string;
  confirmed_by_user: boolean;
  notes: string | null;
  days_until_due: number | null;
  possibly_unused: boolean;
}

export interface SavingsGoal {
  id: string;
  goal_name: string;
  target_amount: string;
  current_amount: string;
  target_date: string | null;
  priority: string;
  status: string;
  notes: string | null;
  progress_percent: number;
  remaining_amount: string;
  required_monthly_contribution: string | null;
  completed_at: string | null;
  contributions: {
    id: string;
    entry_type: string;
    amount: string;
    contribution_date: string;
    notes: string | null;
  }[];
}

export interface Debt {
  id: string;
  debt_name: string;
  debt_type: string;
  principal_amount: string;
  outstanding_balance: string;
  interest_rate: string | null;
  emi_amount: string;
  due_day: number | null;
  due_date: string | null;
  start_date: string | null;
  end_date: string | null;
  payment_frequency: string;
  status: string;
  notes: string | null;
  estimated_months_remaining: number | null;
  is_estimate_approximate: boolean;
  payments: {
    id: string;
    amount: string;
    principal_portion: string | null;
    interest_portion: string | null;
    is_split_known: boolean;
    payment_date: string;
    notes: string | null;
  }[];
}

export interface Investment {
  id: string;
  investment_name: string;
  investment_type: string;
  symbol: string | null;
  quantity: string;
  purchase_price: string;
  purchase_date: string;
  invested_amount: string;
  current_valuation: string;
  unrealised_gain_loss: string;
  gain_loss_percent: number;
  last_valuation_update: string;
  notes: string | null;
}

export interface NotificationItem {
  id: string;
  notification_type: string;
  title: string;
  message: string;
  severity: string;
  is_read: boolean;
  created_at: string;
}
