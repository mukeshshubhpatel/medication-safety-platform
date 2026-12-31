import type { CaseEvidence } from "./Evidence";
export type Priority = "urgent" | "review" | "routine";

export type CaseRow = {
  id: string; status: string; priority: Priority; assessment: string; reasons: string[];
  created_at: string; updated_at: string; assigned_to_id: string | null; emergency: boolean;
  patient: { id: string; name: string; record_number: string | null; age: number | null };
};

export type PatientSummary = {
  id: string; name: string; record_number: string | null; age: number | null; sex: string | null;
  date_of_birth: string | null; conditions: string[]; allergies: string[]; preferred_language: string;
};

export type MedHistory = { change: string; details: Record<string, string>; at: string };

export type DrugInfo = {
  name: string; rxcui: string | null; drug_class: string; common_side_effects: string[];
  important_side_effects: string[]; side_effect_source: string; links: { label: string; url: string }[];
};

export type MedicationView = {
  id: string; name: string; dose: string; status: string; source: string; verified: boolean;
  start_date: string | null; end_date: string | null; created_at: string; info: DrugInfo; history: MedHistory[];
};

export type Safety = {
  interactions: { pair: string; severity: string; mechanism: string; recommendation: string }[];
  hypoglycemia_risk: { score: number; level: string; factors: string[] };
  anticholinergic_burden: { score: number; level: string; items: [string, number][]; note: string };
  sedative_load: { count: number; drugs: string[]; level: string };
  prescribing_cascades: { index_drugs: string[]; added_drugs: string[]; pattern: string }[];
  source: string;
};

export type CheckinAnswer = {
  key: string; tier: string; question: string; answer: "yes" | "no" | "not_sure";
  followups: Record<string, string>; triggering_medications: string[];
};

export type CaseDetail = {
  case: { id: string; status: string; priority: Priority; assessment: string; reasons: string[];
          created_at: string; updated_at: string; assigned_to: { id: string; name: string } | null };
  patient: PatientSummary;
  checkin: { id: string; submitted_at: string; helper_name: string | null; concern: string;
             emergency_signs: string[]; pictures: string[]; words_symptoms?: string[]; medications_at_checkin: { name: string; dose: string }[];
             answers: CheckinAnswer[] };
  linked_medications: Record<string, string[]>;
  medications: MedicationView[];
  safety: Safety;
  timeline: { kind: string; text: string; details: Record<string, unknown>; at: string; by: string }[];
  causality: { id: string; medication_name: string; method: string; score: number; category: string; at: string }[];
  evidence: CaseEvidence | null;
  assessment_options: string[];
  status_options: string[];
};

export type PatientProfile = {
  patient: PatientSummary & { clinical_notes: string };
  medications: MedicationView[];
  safety: Safety;
  checkins: { id: string; submitted_at: string; reported: string[]; case_id: string | null;
              priority: Priority; status: string | null }[];
};
