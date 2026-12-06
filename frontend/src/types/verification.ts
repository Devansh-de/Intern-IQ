export interface DomainReport {
  domain: string;
  is_reachable: boolean;
  http_status: number | null;
  final_url: string | null;
  domain_age_days: number | null;
  created_date: string | null;
  expiry_date: string | null;
  registrar: string | null;
  ssl_valid: boolean;
  ssl_issuer: string | null;
  ssl_expiry: string | null;
  has_mx_records: boolean;
  has_spf_record: boolean;
  has_dmarc_record: boolean;
  notes: string[];
}

export interface WebsiteReport {
  title: string | null;
  description: string | null;
  pages_scanned: string[];
  emails: string[];
  official_domain_emails: string[];
  free_webmail_emails: string[];
  phones: string[];
  addresses: string[];
  social_links: Record<string, string>;
  extracted_cin: string | null;
  extracted_gstin: string | null;
  extracted_udyam: string | null;
  has_privacy_policy: boolean;
  has_terms_of_service: boolean;
  red_flags: string[];
  notes: string[];
}

export interface OfficeReport {
  raw_address: string | null;
  verified_address: string | null;
  all_addresses?: string[];
  latitude: number | null;
  longitude: number | null;
  city: string | null;
  state: string | null;
  country: string | null;
  is_verified: boolean;
  confidence: "high" | "medium" | "low" | "none";
  source: string;
  notes: string[];
}

export interface LinkedInReport {
  profile_url: string | null;
  company_title: string | null;
  summary: string | null;
  industry: string | null;
  followers_or_size: string | null;
  website_match: boolean;
  is_verified: boolean;
  status: "verified" | "discovered_from_website" | "not_found" | "limited_without_search_api";
  source: string;
  notes: string[];
}

export interface RegistryReport {
  cin: string | null;
  cin_format_valid: boolean;
  company_status: string | null;
  incorporation_date: string | null;
  company_class: string | null;
  registered_address: string | null;
  directors: string[];
  license_status: "Active" | "Expired" | "Inactive" | "Unverified";
  msme_udyam_id: string | null;
  msme_status: "Registered" | "Expired" | "Not Found" | "Unverified";
  gstin: string | null;
  gst_status: "Active" | "Format Valid (Unverified)" | "Not Found" | "Invalid";
  source: string;
  is_live_registry_verified: boolean;
  notes: string[];
}

export interface ScoreFactor {
  category: string;
  label: string;
  points: number;
  max_points: number;
  status: "pass" | "warn" | "fail" | "info";
  detail: string;
}

export interface AIAnalysisReport {
  status: "analyzed" | "not_configured" | "error";
  provider: string | null;
  model: string | null;
  legitimacy_assessment: string | null;
  inferred_industry: string | null;
  inferred_headquarters: string | null;
  positive_signals: string[];
  risk_signals: string[];
  review_consensus?: string | null;
  verification_checklist?: string[];
  recommendation_for_student: string | null;
  notes: string[];
}

export interface ReviewItem {
  platform: string;
  title: string;
  snippet: string;
  url: string | null;
  rating: number | null;
  sentiment: "Positive" | "Neutral" | "Negative";
  sentiment_score: number;
}

export interface ReviewSentimentReport {
  status: "analyzed" | "no_reviews_found" | "unavailable";
  total_reviews: number;
  average_rating: number | null;
  overall_sentiment: "Positive" | "Mixed" | "Negative" | "Scam Warning" | "Unknown";
  sentiment_score: number;
  positive_count: number;
  neutral_count: number;
  negative_count: number;
  scam_keywords_found: string[];
  reviews: ReviewItem[];
  notes: string[];
}

export interface MLScamPrediction {
  random_forest_scam_prob: number;
  xgboost_scam_prob: number;
  combined_scam_prob: number;
  risk_label: "Low Scam Risk" | "Moderate Risk" | "High Scam Risk";
  top_signals: string[];
}

export interface DocumentVerificationResponse {
  filename: string;
  doc_type: "offer_letter" | "internship_certificate";
  verdict: "Likely Genuine" | "Suspicious" | "High Risk";
  trust_score: number;
  fake_logo_check: string;
  missing_signature_check: string;
  suspicious_wording_check: string;
  grammar_issues_check: string;
  extracted_company_name: string | null;
  extracted_cin_or_id: string | null;
  ai_summary: string;
  red_flags: string[];
  ml_scam_report: MLScamPrediction;
  analyzed_by: string;
}

export interface VerificationResponse {
  id: number | null;
  checked_at: string;
  company_name: string;
  website_url: string;
  trust_score: number;
  verdict: "Likely Genuine" | "Moderate Risk" | "High Risk";
  summary: string;
  domain_report: DomainReport;
  website_report: WebsiteReport;
  office_report: OfficeReport;
  linkedin_report: LinkedInReport;
  registry_report: RegistryReport;
  ai_report?: AIAnalysisReport | null;
  review_report?: ReviewSentimentReport | null;
  ml_scam_report?: MLScamPrediction | null;
  score_factors: ScoreFactor[];
}

export interface HistorySummary {
  id: number;
  company_name: string;
  website_url: string;
  trust_score: number;
  verdict: string;
  checked_at: string;
}
