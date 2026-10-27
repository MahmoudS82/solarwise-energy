export type ScenarioId = 'S0' | 'S1' | 'S2' | 'S3';
export type Metric = { value: number | null; status: string; candidates: number[] };
export type Hour = {
  timestamp: string; load_kw: number; pv_kw: number; existing_rooftop_kw: number; added_rooftop_kw: number;
  grid_import_kw: number; export_kw: number; charge_kw: number; discharge_kw: number;
  stored_kwh: number | null; soc_percent: number | null; onpeak: boolean;
  building_source: string; floor_sources: string[];
};
export type Annual = { bill_thb: number; saving_thb: number; npv_thb: number; pv_kwp: number; battery_kwh: number;
  import_kwh: number; peak_kw: number; om_thb: number; capex_thb: number; payback: Metric; irr: Metric };
export type Asset = { id: string; name: string; enabled: boolean; capacity_kwp: number; production_source: {reference: string}; connection_mode: string };
export type Overview = {
  scenario: { id: ScenarioId; name: string; snapshot_id: string; read_only: boolean };
  period: { selected_date: string; month: string; annual_year: number; available_from: string; available_to: string };
  source: { filename: string; sha256: string; timezone_basis: string; power_basis: string; computed_at: string;
    pv_basis: string; quality: { filled_floor_energy_share: number; building_hours: Record<string, number> } };
  assets: Asset[]; hours: Hour[];
  day: { load_kwh: number; pv_kwh: number; import_kwh: number; export_kwh: number; mixed_hours: number };
  battery: { enabled: boolean; capacity_kwh: number | null; power_kw: number | null; initial_energy_kwh: number | null;
    annual_final_energy_kwh: number | null; grid_charging: boolean; dispatch: string };
  monthly_bill: { demand_thb: number; energy_thb: number; service_thb: number; ft_thb: number; service_ft_thb: number; vat_thb: number; export_revenue_thb: number };
  accounting: { building_import_charges_thb: number; building_export_credit_thb: number; building_bill_thb: number;
    combined_net_energy_expenditure_thb: number; plant_sales_revenue_thb: number | null; plant_operating_costs_thb: number | null };
  annual: Annual; comparison: (Annual & { id: ScenarioId; name: string })[];
  finance: { horizon_years: number; discount_rate: number };
  monthly_comparison: { baseline_bill_thb: number; selected_bill_thb: number; baseline_peak_kw: number; selected_peak_kw: number };
  tariff: { peak_start: number; peak_end: number; calendar: string; status: string };
  limitations: string[];
};
