export interface RiskSummary {
  clients_total: number;
  ca_total_estime: number;
  clients_risque: number;
  ca_risque: number;
  part_ca_risque: number;
  clients_dormants: number;
  ca_dormant: number;
  part_ca_dormant: number;
  dormants_90_179: number;
  dormants_180_plus: number;
  clients_perdus: number;
  ca_perdu: number;
  clients_fermes: number;
  ca_ferme: number;
  clients_candidats_fermeture: number;
  ca_candidat_fermeture: number;
  source_activite: string;
  date_reference: string;
}

export interface DormantAccount {
  organisation: string;
  total_jobs: number;
  total_tenders: number;
  total_interactions: number;
  premiere_activite: string;
  derniere_activite: string;
  jours_depuis_pub: number;
  rfm_score: number;
  segment: string;
  predicted_churn: number;
  priority: string;
  action: string;
  ca_estime: number;
  ca_estime_split: number;
  est_dormant: boolean;
}

export interface StructuralLoss {
  id: number;
  organisation: string;
  loss_date: string;
  reason: string;
  total_interactions: number;
  ca_estime: number;
}
