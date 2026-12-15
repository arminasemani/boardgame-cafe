export type UserRole = 'admin' | 'manager' | 'staff' | 'salon';

export interface User {
  id: number;
  username: string;
  email?: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  phone?: string;
  created_at: string;
}

export interface EmployeeShift {
  id: number;
  employee_id: number;
  clock_in: string;
  clock_out?: string;
  duration_minutes?: number;
  notes?: string;
}

export interface Employee {
  id: number;
  user_id?: number;
  full_name: string;
  phone: string;
  role_title: string;
  hourly_wage: number;
  is_active: boolean;
  current_shift?: EmployeeShift;
  created_at: string;
}

export interface MembershipLevel {
  id: number;
  name: string;
  persian_name: string;
  tier_type?: 'points' | 'attendance' | 'purchase';
  min_visits?: number;
  visit_period?: 'week' | 'month' | null;
  min_points: number;
  min_spend?: number;
  discount_percent: number;
  description?: string;
  benefits?: string;
  perk_description?: string;
  display_order?: number;
  is_active: boolean;
  created_at: string;
}

export interface CustomerDetailOut extends Customer {
  recent_sessions?: any[];
  points_transactions?: any[];
}

export interface Customer {
  id: number;
  name: string;
  phone?: string;
  is_club_member: boolean;
  registration_date: string;
  membership_level_id?: number;
  membership_level?: MembershipLevel;
  paid_membership_expires_at?: string | null;
  points: number;
  total_visits: number;
  total_game_hours: number;
  total_spending: number;
  notes?: string;
  created_at: string;
}

export interface ShelfPosition {
  id: number;
  shelf_id: number;
  shelf_name: string;
  level: number;
  position: number;
  row_number: number;
  column_number: number;
  label: string;
  is_occupied: boolean;
}

export interface Shelf {
  id: number;
  name: string;
  description?: string;
  rows_count: number;
  columns_count: number;
  category_hint?: string;
  positions: ShelfPosition[];
  created_at: string;
}

export interface BoardgamePersonnel {
  id: number;
  user_id?: number;
  employee_id?: number;
  full_name: string;
  username?: string;
  role?: string;
  is_active: boolean;
}

export type OwnershipType = 'cafe' | 'personnel' | 'club_member' | 'external';

export interface Boardgame {
  id: number;
  name: string;
  persian_name: string;
  english_name?: string;
  description?: string;
  min_players: number;
  max_players: number;
  estimated_play_time: number;
  estimated_time?: number;
  category: string;
  difficulty: string;
  shelf_position_id?: number;
  custom_position_text?: string;
  position_display?: string;
  shelf_position?: ShelfPosition;
  status: 'Available' | 'In Use' | 'Reserved' | 'Maintenance' | 'Missing';
  total_copies: number;
  notes?: string;
  image_url?: string;
  qr_code_identifier: string;
  barcode?: string;
  qr_code?: string;
  qr_svg?: string;
  owner_name?: string;
  ownership_type?: OwnershipType;
  is_original?: boolean;
  is_playing?: boolean;
  personnel?: BoardgamePersonnel[];
  personnel_ids?: number[];
  times_played: number;
  total_play_minutes: number;
  created_at: string;
}

export interface GoogleSheetsSyncStatus {
  sync_enabled: boolean;
  spreadsheet_url: string;
  spreadsheet_id: string;
  sheet_name: string;
  sync_interval_seconds: number;
  has_credentials: boolean;
  service_account_email?: string;
  pending_queue_count: number;
  failed_queue_count: number;
  last_push_at?: string;
  last_pull_at?: string;
  last_error?: string;
  headers: string[];
}

export interface GameSessionSegment {
  id: number;
  session_id: number;
  boardgame_id: number;
  boardgame_name?: string;
  start_time: string;
  end_time?: string;
  is_active?: boolean;
  duration_minutes?: number;
  formatted_duration?: string;
  notes?: string;
  boardgame?: Boardgame;
}

export interface SessionParticipant {
  id: number;
  session_id: number;
  customer_id?: number;
  name: string;
  phone?: string;
  player_name?: string;
  player_phone?: string;
  join_time: string;
  leave_time?: string;
  joined_at?: string;
  left_at?: string;
  status: string;
  is_settled?: boolean;
  is_active?: boolean;
  is_paused?: boolean;
  is_club_member?: boolean;
  actual_minutes?: number;
  billable_minutes?: number;
  applied_hourly_rate?: number;
  total_charge?: number;
  settled_fee?: number;
  calculated_fee?: number;
  points_earned?: number;
  notes?: string;
  customer?: Customer;
  membership_level_name?: string;
  discount_percent?: number;
  discount_amount?: number;
  game_fee?: number;
  orders_fee?: number;
  allocated_order_items?: any[];
  game_services_fee?: number;
  allocated_game_services?: any[];
  total_with_orders?: number;
}

export type SessionPlayer = SessionParticipant;

export interface TableGroup {
  id: number;
  name: string;
  display_order: number;
  tables_count?: number;
  created_at?: string;
  updated_at?: string;
}

export interface CafeTable {
  id: number;
  table_number: number;
  name?: string;
  group_id?: number;
  group_name?: string;
  display_name?: string;
  capacity: number;
  status: 'Available' | 'Occupied' | 'Non-boardgame' | 'غیر بردگیم' | 'Reserved' | 'Cleaning' | 'Out of service';
  custom_hourly_rate?: number;
  is_real?: boolean;
  current_session_id?: number;
  notes?: string;
  created_at: string;
}

export interface TableVisual extends CafeTable {
  current_boardgame_name?: string;
  current_boardgame_id?: number;
  current_players?: number;
  current_customer_name?: string;
  current_customer_phone?: string;
  non_boardgame_customer_id?: number | null;
  session_start_time?: string;
  current_duration_minutes?: number;
  unpaid_orders_count: number;
  unpaid_orders_total: number;
  game_services_count?: number;
  game_services_total?: number;
  is_game_stopped?: boolean;
  participants?: SessionParticipant[];
  game_segments?: GameSessionSegment[];
  upcoming_reservation?: {
    id?: number;
    status?: string;
    start_time?: string;
    end_time?: string;
    customer_name?: string;
    number_of_people?: number;
    [key: string]: unknown;
  } | null;
  reservation_alert_state?: string;
}

export interface GameSession {
  id: number;
  table_id: number;
  boardgame_id: number;
  customer_id?: number;
  staff_user_id?: number;
  number_of_players: number;
  start_time: string;
  end_time?: string;
  duration_minutes?: number;
  status: 'active' | 'completed' | 'cancelled';
  notes?: string;
  table?: CafeTable;
  boardgame?: Boardgame;
  customer?: Customer;
  players?: SessionParticipant[];
  participants?: SessionParticipant[];
  segments?: GameSessionSegment[];
}

export interface Reservation {
  id: number;
  customer_name: string;
  customer_phone: string;
  customer_id?: number;
  table_id: number;
  boardgame_id?: number;
  number_of_people: number;
  reservation_date: string;
  start_time: string;
  end_time: string;
  status: 'Pending' | 'Confirmed' | 'Active' | 'Completed' | 'Cancelled' | 'No-show';
  notes?: string;
  customer?: Customer;
  table?: CafeTable;
  boardgame?: Boardgame;
}

export type ProductCategory = string;

export interface Product {
  id: number;
  name: string;
  persian_name: string;
  category: ProductCategory;
  price: number;
  is_available: boolean;
  has_custom_printers?: boolean;
  printer_ids?: number[];
  printers?: Array<{ id: number; name: string; connection_type: string; is_active: boolean }>;
  description?: string;
  image_url?: string;
}

export interface OrderItem {
  id: number;
  order_id: number;
  product_id: number;
  participant_id?: number;
  title?: string;
  quantity: number;
  unit_price: number;
  total_price: number;
  is_shared?: boolean;
  is_paid?: boolean;
  notes?: string | null;
  version?: number;
  product?: Product;
}

export interface Order {
  id: number;
  customer_id?: number;
  table_id?: number;
  session_id?: number;
  staff_user_id?: number;
  status: string;
  payment_status: 'unpaid' | 'paid';
  total_price: number;
  notes?: string;
  created_at: string;
  items: OrderItem[];
}

export interface CheckoutPreview {
  session_id: number;
  table_id: number;
  table_number: number;
  boardgame_name: string;
  number_of_players: number;
  start_time: string;
  end_time: string;
  duration_minutes: number;
  formatted_duration: string;
  game_hourly_rate: number;
  hourly_game_fee?: number;
  game_services_fee?: number;
  game_services_items?: any[];
  game_fee: number;
  total_historical_game_fee?: number;
  orders_fee: number;
  subtotal: number;
  membership_discount_percent: number;
  discount_amount: number;
  final_amount: number;
  points_to_earn: number;
  points_per_customer: number;
  orders_items: any[];
  customers: any[];
  participants: SessionParticipant[];
  game_segments: GameSessionSegment[];
  is_non_boardgame?: boolean;
  customer_id?: number;
  tax_available?: boolean;
  tax_rate?: number;
  tax_label?: string;
  taxable_base?: number;
  tax_amount?: number;
  total_payable_with_tax?: number;
  total_payable_without_tax?: number;
}

export interface InvoiceItem {
  id: number;
  invoice_id: number;
  item_type: string;
  participant_id?: number;
  product_id?: number;
  game_service_id?: number;
  title: string;
  quantity: number;
  unit_price: number;
  price_at_time_of_invoice?: number;
  total_price: number;
  actual_minutes?: number;
  billable_minutes?: number;
  notes?: string;
}

export interface InvoicePayment {
  id: number;
  invoice_id: number;
  amount: number;
  payment_method: string;
  status: string;
  reference_code?: string;
  notes?: string;
  created_at: string;
}

export interface InvoicePlayerEntry {
  name?: string;
  customer_id?: number;
  phone?: string;
  membershipStatus: 'member' | 'non_member';
  membershipId?: string;
  membershipLevelName?: string;
  duration: number;
  durationUnit: 'minutes' | 'hours';
  hourlyRate: number | '';
  price_at_time_of_invoice?: number;
  discountType: 'percent' | 'fixed';
  discount: number;
  finalAmount: number;
}

export interface Invoice {
  id: number;
  invoice_number: string;
  session_id?: number;
  table_id?: number;
  customer_id?: number;
  participant_id?: number;
  created_by_id?: number;
  status: 'DRAFT' | 'OPEN' | 'PAID' | 'PARTIALLY_PAID' | 'VOID' | 'CANCELLED';
  payment_status: 'paid' | 'unpaid' | 'voided' | 'cancelled';
  payment_method: string;
  subtotal: number;
  game_service_fee: number;
  orders_fee: number;
  discount_amount: number;
  final_amount: number;
  points_earned: number;
  is_voided: boolean;
  voided_by_id?: number;
  voided_at?: string;
  void_reason?: string;
  is_deleted?: boolean;
  deleted_at?: string;
  notes?: string;
  created_at: string;
  updated_at?: string;
  table?: CafeTable;
  customer?: Customer;
  session?: GameSession;
  boardgame_id?: number;
  boardgame_name?: string;
  is_non_boardgame?: boolean;
  items?: InvoiceItem[];
  payments?: InvoicePayment[];
  players?: InvoicePlayerEntry[];
  tax_enabled?: boolean;
  tax_rate?: number;
  taxable_base?: number;
  tax_amount?: number;
  tax_label?: string;
  default_invoice_printer_id?: number | null;
  is_manual?: boolean;
  is_historical?: boolean;
  checkout_time?: string;
}

export type Checkout = Invoice;

export interface CafeSettings {
  cafe_name?: string;
  game_service_hourly_price_per_person: number;
  member_hourly_rate?: number;
  non_member_hourly_rate?: number;
  membership_discount_percent?: number;
  billing_interval_minutes: number;
  points_award_rate: number;
  hourly_rate_per_person?: number;
  rounding_minutes?: number;
  boardgame_team_cafe_share_rate?: number;
  boardgame_team_game_share_rate?: number;
}

export interface DashboardStats {
  active_tables_count: number;
  available_tables_count: number;
  total_tables_count: number;
  active_game_sessions_count: number;
  today_visits_count: number;
  today_club_members_count?: number;
  today_guests_count?: number;
  today_revenue: number;
  today_cafe_sales?: number;
  today_game_sales?: number;
  today_non_boardgame_cafe_sales?: number;
  non_boardgame_tables_count?: number;
  boardgame_team_share?: number;
  boardgame_team_cafe_share_rate?: number;
  boardgame_team_game_share_rate?: number;
  active_reservations_count: number;
  on_duty_employees_count: number;
}

export interface AuditLog {
  id: number;
  user_id?: number;
  username: string;
  action: string;
  entity: string;
  entity_id?: string;
  details: string;
  ip_address?: string;
  created_at: string;
}

export interface GameServiceItem {
  id: number;
  name: string;
  category: string;
  description?: string;
  price: number;
  cafe_share_percent: number;
  is_active: boolean;
  created_at: string;
}

export interface SessionGameService {
  id: number;
  session_id: number;
  table_id?: number;
  game_service_id: number;
  game_service_name?: string;
  participant_id?: number;
  participant_name?: string;
  quantity: number;
  unit_price: number;
  total_price: number;
  is_paid: boolean;
  notes?: string;
  created_at: string;
}

export interface PaymentMethod {
  id: number;
  name: string;
  code: string;
  description?: string;
  pos_port?: string;
  display_order: number;
  is_active: boolean;
  created_at?: string;
  updated_at?: string;
}

export interface KitchenPrinter {
  id: number;
  name: string;
  ip_address?: string;
  port: number;
  connection_type: 'network' | 'usb' | 'os' | 'browser';
  os_printer_name?: string | null;
  usb_vendor_id?: string | null;
  usb_product_id?: string | null;
  usb_device_path?: string | null;
  usb_interface?: number;
  usb_in_endpoint?: string | null;
  usb_out_endpoint?: string | null;
  paper_width: '80mm' | '58mm' | string;
  is_active: boolean;
  is_kitchen_selected: boolean;
  is_invoice_selected?: boolean;
  notes?: string;
  created_at?: string;
  updated_at?: string;
}

export interface KitchenTicketItemDiff {
  product_id?: number;
  title: string;
  old_quantity: number;
  new_quantity: number;
  delta: number;
  change_type: 'added' | 'increased' | 'decreased' | 'cancelled';
}

export interface KitchenTicketDispatch {
  id: number;
  ticket_id: number;
  printer_id?: number;
  printer_name: string;
  status: 'submitted' | 'acknowledged' | 'printed' | 'failed' | string;
  error_message?: string;
  attempt_count: number;
  dispatched_at: string;
}

export interface KitchenTicket {
  id: number;
  ticket_number: string;
  invoice_id?: number;
  order_id?: number;
  table_id?: number;
  table_name?: string;
  ticket_type: 'new' | 'change' | 'cancellation' | 'full_reprint' | string;
  raw_content: string;
  items_json: string;
  status: 'pending' | 'submitted' | 'partial_failed' | 'failed' | 'printed' | string;
  created_by_id?: number;
  created_at: string;
  dispatched_at?: string;
  dispatches?: KitchenTicketDispatch[];
}

export interface KitchenDispatchResponse {
  ticket: KitchenTicket;
  printers_attempted: number;
  printers_succeeded: number;
  printers_failed: number;
  message: string;
  browser_print_required: boolean;
  browser_ticket_content?: string;
}

export interface LicenseStatus {
  is_valid: boolean;
  status: string;
  status_label_fa: string;
  message: string;
  installation_id: string;
  license_id?: string | null;
  product_id?: string | null;
  customer_id?: string | null;
  customer_name?: string | null;
  issued_at?: string | null;
  issued_at_jalali?: string | null;
  expires_at?: string | null;
  expires_at_jalali?: string | null;
  days_remaining?: number | null;
  clock_tampered: boolean;
  tamper_reason?: string | null;
  last_seen_utc?: string | null;
  activated_at?: string | null;
  activated_at_jalali?: string | null;
  activated_by?: string | null;
  server_time_utc?: string | null;
  enforcement_enabled: boolean;
}

export interface LicenseAuditLogItem {
  id: number;
  event_type: string;
  status: string;
  license_id?: string | null;
  actor_username?: string | null;
  client_ip?: string | null;
  details?: string | null;
  created_at?: string | null;
  created_at_jalali?: string | null;
}

export interface PaymentAllocationInput {
  payment_method: string;
  amount: number;
  reference_code?: string;
}

export interface StaffAccountSummary {
  employee_id: number;
  name: string;
  phone: string;
  role: string;
  is_active: boolean;
  account_balance: number;
  transactions_count: number;
  last_transaction_at?: string | null;
}

export interface StaffAccountTransaction {
  id: number;
  employee_id: number;
  employee_name?: string;
  invoice_id?: number | null;
  invoice_number?: string | null;
  amount: number;
  old_balance: number;
  new_balance: number;
  difference: number;
  balance_after: number;
  transaction_type: string;
  source: string;
  reason?: string | null;
  actor_user_id?: number | null;
  actor_username: string;
  created_at: string;
}

export interface StaffAccountReportInvoice {
  id: number;
  invoice_number: string;
  created_at: string;
  final_amount: number;
  subtotal: number;
  game_service_fee: number;
  orders_fee: number;
  discount_amount: number;
  tax_amount: number;
  status: string;
  payment_status: string;
  payment_method: string;
  table_number?: number | null;
  boardgame_name?: string | null;
  customer_name?: string | null;
  notes?: string | null;
}

export interface StaffAccountActivity extends StaffAccountTransaction {
  is_edit: boolean;
}

export interface StaffAccountReportSummary {
  invoices_count: number;
  invoices_total: number;
  settlements_total: number;
  adjustments_count: number;
  adjustments_total: number;
  activities_count: number;
  opening_balance: number;
  closing_balance: number;
  net_change: number;
  current_balance: number;
}

export interface StaffAccountReport {
  employee: StaffAccountSummary;
  start_date_jalali?: string | null;
  end_date_jalali?: string | null;
  start_date_gregorian?: string | null;
  end_date_gregorian?: string | null;
  invoices: StaffAccountReportInvoice[];
  activities: StaffAccountActivity[];
  summary: StaffAccountReportSummary;
}
