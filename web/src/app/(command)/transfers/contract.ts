export const transferStates: Record<string, string> = {
  PENDING: "Análise da transferência", APPROVED: "Cadastro pendente",
  APPLIED: "Ingresso registrado", REJECTED: "Transferência negada",
  CANCELLED: "Cancelada", LEGACY_APPROVED: "Aprovação histórica",
};
export type TransferSummary = {
  ticket_id: number; protocol: string; requester_id: string;
  mta_nick: string | null; origin_organization: string | null; origin_rank: string | null;
  status: string; assigned_to: string | null; created_at: number; updated_at: number;
};
export type TransferDossier = TransferSummary & {
  version: number; character_id: string | null; motivation: string | null; ticket_status: string;
  approved_rank: { id: number; name: string; level: number } | null;
  max_rank_level_snapshot: number | null;
  decided_by: string | null; decided_at: number | null; decision_reason: string | null;
  applied_by: string | null; applied_at: number | null;
  registration: { status: string; reason: string | null; reviewed_by: string | null; reviewed_at: number | null } | null;
  rank_options: { id: number; name: string; level: number }[];
  history: { id: number; event_type: string; actor_id: string | null; created_at: number; reason: string | null }[];
  history_has_more: boolean;
};
