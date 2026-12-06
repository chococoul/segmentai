import { Link, useParams } from "react-router-dom";
import { useEffect, useState } from "react";
import axios from "axios";

import MainLayout from "../../layouts/MainLayout";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
} from "recharts";
import DataTable from "react-data-table-component";
import { motion } from "framer-motion";
import {
  Ban,
  ClipboardList,
  FileText,
  HeartPulse,
  Mail,
  Phone,
  Sparkles,
  TrendingUp,
  Wallet,
} from "lucide-react";
import InfoTooltip from "../../components/ui/InfoTooltip";
import Avatar from "../../components/ui/Avatar";
import Badge from "../../components/ui/Badge";
import type { BadgeTone } from "../../components/ui/Badge";
import Card from "../../components/ui/Card";
import { useCompactLayout } from "../../lib/useCompactLayout";
import { apiUrl } from "../../lib/api";
import { churnBarColor, churnColor } from "../../lib/seuils";
import {
  formatFcfa,
  formatCompactFcfa,
} from "../../components/risk/formatters";

// ============================================================================
// Types — alignés sur GET /api/client-360/{organisation}
// ============================================================================

interface ClientIdentite {
  organisation: string;
  variantes: string[];
  premiere_activite: string;
  derniere_activite: string;
  jours_inactivite: number;
  source: string;
  fraicheur: string;
}

interface ClientScoring {
  rfm_score: number;
  recency_score: number;
  frequency_score: number;
  monetary_score: number;
  segment: string;
  predicted_churn: number;
  priority: string;
  action: string;
  est_dormant: boolean;
  est_perdu: boolean;
  est_ferme: boolean;
  fermeture_candidate: boolean;
  activite_ailleurs: boolean;
  fermeture: string;
  rythme_jours: number | null;
  silence_norme: number;
  rythme_depasse: boolean;
  raisons: string[];
}

interface ClientValeur {
  ca_estime: number;
  part_ao: number;
  rang_portefeuille: number;
}

interface ClientRelation {
  derniere_action: string;
  jours_depuis_contact: number | null;
  touches_90j: number;
  taux_reponse: number;
  prochaine_action: string | null;
  proprietaire: string | null;
  statut: string;
}

interface ClientInsight {
  constat: string;
  cause: string;
  recommandation: string;
  confiance: string;
}

interface ClientNote {
  auteur: string;
  note: string;
  note_date: string;
}

interface ReactivationHistory {
  action_date: string;
  channel: string;
  result: string;
  notes: string;
}

interface ClientCampaign {
  send_date: string;
  campaign_name: string;
  channel: string;
  status: string;
  opened: number;
  clicked: number;
  notes: string;
}

interface ClientLoss {
  loss_date: string;
  reason: string;
}

interface Client360 {
  identite: ClientIdentite;
  scoring: ClientScoring;
  valeur: ClientValeur;
  volumes: {
    total_jobs: number;
    total_tenders: number;
    total_interactions: number;
  };
  relation: ClientRelation;
  crm: {
    notes: ClientNote[];
    actions: ReactivationHistory[];
    campagnes: ClientCampaign[];
    pertes: ClientLoss[];
  };
  insight: ClientInsight;
}

interface RecentActivity {
  titre: string;
  date_publication_date: string;
  type: string;
}

interface ActivityHistory {
  annee: number;
  jobs: number;
  tenders: number;
}

// ============================================================================
// Helpers d'affichage
// ============================================================================

const AUTEUR_DEFAUT = "Sayon";

const PRIORITE_TONE: Record<string, BadgeTone> = {
  Critique: "danger",
  Haute: "warning",
  Normale: "info",
  Faible: "neutral",
};

const SEGMENT_TONE: Record<string, BadgeTone> = {
  VIP: "accent",
  "Fidèle": "success",
  "À risque": "warning",
  "À reconquérir": "danger",
};

function resultTone(result: string): BadgeTone {
  if (result === "En attente") return "warning";
  if (result === "Réponse positive") return "success";
  if (result === "À relancer") return "info";
  return "danger";
}

function formatDateFr(value?: string | null): string {
  if (!value) return "—";

  const part = String(value).split(" ")[0];
  const [annee, mois, jour] = part.split("-").map(Number);

  if (!annee || !mois || !jour) return value;

  return new Date(annee, mois - 1, jour).toLocaleDateString("fr-FR");
}

function formatDateTimeFr(value?: string | null): string {
  if (!value) return "—";

  const normalized = value.includes("T")
    ? value
    : value.replace(" ", "T");
  const date = new Date(normalized);

  if (Number.isNaN(date.getTime())) return value;

  return date.toLocaleString("fr-FR");
}

// ============================================================================
// Page
// ============================================================================

export default function ClientDetails() {
  const { organisation } = useParams();
  const compact = useCompactLayout();

  const [client, setClient] = useState<Client360 | null>(null);
  const [history, setHistory] = useState<ActivityHistory[]>([]);
  const [activities, setActivities] = useState<RecentActivity[]>([]);

  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);
  const [loadError, setLoadError] = useState("");

  const [newNote, setNewNote] = useState("");
  const [noteSaving, setNoteSaving] = useState(false);
  const [noteError, setNoteError] = useState("");

  const [showActionModal, setShowActionModal] = useState(false);
  const [channel, setChannel] = useState("Téléphone");
  const [result, setResult] = useState("En attente");
  const [comment, setComment] = useState("");
  const [actionSaving, setActionSaving] = useState(false);
  const [actionError, setActionError] = useState("");

  const API = apiUrl("/api");

  // Source unique de vérité : le même moteur que la liste et le dashboard.
  const loadClient = async () => {
    try {
      const res = await axios.get(
        `${API}/client-360/${encodeURIComponent(organisation ?? "")}`,
      );
      setClient(res.data);
      setNotFound(false);
      setLoadError("");
    } catch (err) {
      if (axios.isAxiosError(err) && err.response?.status === 404) {
        setNotFound(true);
        setLoadError("");
      } else {
        setLoadError(
          "Impossible de charger la fiche client. Le service est peut-être arrêté.",
        );
      }
    }
  };

  const loadSideData = async () => {
    const [historique, recent] = await Promise.allSettled([
      axios.get(
        `${API}/client-history/${encodeURIComponent(organisation ?? "")}`,
      ),
      axios.get(
        `${API}/client-recent-activity/${encodeURIComponent(organisation ?? "")}`,
      ),
    ]);

    if (historique.status === "fulfilled") {
      setHistory(historique.value.data);
    }

    if (recent.status === "fulfilled") {
      setActivities(recent.value.data);
    }
  };

  useEffect(() => {
    let annule = false;

    const charger = async () => {
      setLoading(true);
      await Promise.all([loadClient(), loadSideData()]);
      if (!annule) setLoading(false);
    };

    charger();

    return () => {
      annule = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [organisation]);

  const addNote = async () => {
    const texte = newNote.trim();

    if (!texte) {
      setNoteError("La note ne peut pas être vide.");
      return;
    }

    setNoteSaving(true);
    setNoteError("");

    try {
      await axios.post(`${API}/client-notes`, {
        organisation: client?.identite.organisation ?? organisation,
        auteur: AUTEUR_DEFAUT,
        note: texte,
      });

      setNewNote("");
      await loadClient();
    } catch {
      setNoteError("Enregistrement de la note impossible. Réessayez.");
    } finally {
      setNoteSaving(false);
    }
  };

  const saveAction = async () => {
    setActionSaving(true);
    setActionError("");

    try {
      await axios.post(`${API}/client-reactivation-history`, {
        organisation: client?.identite.organisation ?? organisation,
        channel,
        result,
        notes: comment,
      });

      await loadClient();
      setShowActionModal(false);
      setComment("");
    } catch {
      setActionError("Enregistrement de l'action impossible. Réessayez.");
    } finally {
      setActionSaving(false);
    }
  };

  // -------------------------------------------------------------------------
  // États : chargement, introuvable, erreur
  // -------------------------------------------------------------------------

  if (loading) {
    return (
      <MainLayout>
        <div className="bg-white rounded-2xl p-10 shadow-sm flex items-center gap-4">
          <div className="w-6 h-6 border-2 border-blue-600 border-t-transparent rounded-full animate-spin" />

          <p className="text-slate-500">
            Chargement de la fiche client…
          </p>
        </div>
      </MainLayout>
    );
  }

  if (notFound) {
    return (
      <MainLayout>
        <div className="bg-white rounded-2xl p-10 shadow-sm max-w-2xl">
          <h1 className="text-2xl font-bold">Organisation introuvable</h1>

          <p className="text-slate-500 mt-3">
            Aucun compte ne correspond à « {organisation} » dans le scoring
            temps réel. Vérifiez l'orthographe ou revenez à la liste de
            réactivation.
          </p>

          <Link
            to="/reactivation-clients"
            className="inline-block mt-6 bg-accent text-white px-5 py-3 rounded-xl transition hover:bg-accent-dark"
          >
            Retour à la liste
          </Link>
        </div>
      </MainLayout>
    );
  }

  if (loadError || !client) {
    return (
      <MainLayout>
        <div className="bg-white rounded-2xl p-10 shadow-sm max-w-2xl">
          <h1 className="text-2xl font-bold text-red-600">
            Erreur de chargement
          </h1>

          <p className="text-slate-500 mt-3">
            {loadError || "La fiche client n'a pas pu être chargée."}
          </p>

          <button
            onClick={() => {
              setLoading(true);
              loadClient().then(() => setLoading(false));
            }}
            className="mt-6 bg-accent text-white px-5 py-3 rounded-xl transition hover:bg-accent-dark"
          >
            Réessayer
          </button>
        </div>
      </MainLayout>
    );
  }

  const { identite, scoring, valeur, volumes, relation, crm, insight } =
    client;

  // -------------------------------------------------------------------------
  // Colonnes de tableaux
  // -------------------------------------------------------------------------

  const activityColumns = [
    {
      name: "Titre",
      selector: (row: RecentActivity) => row.titre,
      grow: 4,
      wrap: true,
      sortable: true,
    },
    {
      name: "Date",
      selector: (row: RecentActivity) => row.date_publication_date,
      sortable: true,
      center: true,
    },
    {
      name: "Type",
      cell: (row: RecentActivity) => (
        <Badge tone={row.type === "Job" ? "info" : "warning"}>{row.type}</Badge>
      ),
      center: true,
    },
  ];

  const historyColumns = [
    {
      name: "Date",
      selector: (row: ReactivationHistory) => formatDateTimeFr(row.action_date),
      sortable: true,
    },
    {
      name: "Canal",
      selector: (row: ReactivationHistory) => row.channel,
      sortable: true,
    },
    {
      name: "Résultat",
      cell: (row: ReactivationHistory) => (
        <Badge tone={resultTone(row.result)}>{row.result}</Badge>
      ),
    },
    {
      name: "Commentaire",
      selector: (row: ReactivationHistory) => row.notes,
      wrap: true,
      grow: 2,
    },
  ];

  const campaignColumns = [
    {
      name: "Date",
      selector: (row: ClientCampaign) => formatDateFr(row.send_date),
      sortable: true,
    },
    {
      name: "Campagne",
      selector: (row: ClientCampaign) => row.campaign_name,
      grow: 3,
      wrap: true,
      sortable: true,
    },
    {
      name: "Canal",
      selector: (row: ClientCampaign) => row.channel || "—",
    },
    {
      name: "Statut",
      cell: (row: ClientCampaign) => (
        <Badge tone="neutral">{row.status || "—"}</Badge>
      ),
    },
    {
      name: "Ouvertures",
      selector: (row: ClientCampaign) => Number(row.opened ?? 0),
      center: true,
      sortable: true,
    },
    {
      name: "Clics",
      selector: (row: ClientCampaign) => Number(row.clicked ?? 0),
      center: true,
      sortable: true,
    },
  ];

  // -------------------------------------------------------------------------
  // Rendu
  // -------------------------------------------------------------------------

  return (
    <MainLayout>
      <div className="space-y-6">
        <Card>
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="flex items-start gap-4">
              <Avatar name={identite.organisation} size="lg" />
              <div>
                <h1 className="text-3xl font-bold text-ink sm:text-4xl">
                  {identite.organisation}
                </h1>
                <p className="mt-1 text-sm text-slate-500">
                  Fiche client stratégique
                </p>
                {identite.variantes.length > 1 && (
                  <p className="mt-1 text-xs text-slate-400">
                    Variantes regroupées : {identite.variantes.join(" · ")}
                  </p>
                )}
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {!scoring.est_ferme && (
                <Badge tone={PRIORITE_TONE[scoring.priority] ?? "neutral"} dot>
                  Priorité · {scoring.priority}
                </Badge>
              )}

              {!scoring.est_ferme && (
                <Badge tone={SEGMENT_TONE[scoring.segment] ?? "neutral"} dot>
                  Segment RFM · {scoring.segment}
                </Badge>
              )}

              {scoring.est_dormant && (
                <Badge tone="warning">Grand compte dormant</Badge>
              )}

              {scoring.fermeture_candidate && (
                <Badge tone="info">À vérifier</Badge>
              )}

              {scoring.activite_ailleurs && (
                <Badge tone="info">Publie ailleurs</Badge>
              )}

              {scoring.est_perdu ? (
                <Badge tone="neutral">Compte perdu</Badge>
              ) : (
                scoring.est_ferme && (
                  <Badge tone="neutral" variant="solid">
                    Fermé
                  </Badge>
                )
              )}
            </div>
          </div>

          <p className="mt-4 text-xs text-slate-400">
            Source {identite.source} · fraîcheur du{" "}
            {formatDateFr(identite.fraicheur)}
          </p>
        </Card>

        {scoring.est_ferme && crm.pertes.length === 0 && (
          <div className="bg-slate-100 border border-slate-300 rounded-2xl p-4 text-slate-700">
            <p className="font-semibold">Compte fermé</p>

            <p className="text-sm mt-1">
              {scoring.fermeture}. Aucune relance n'est programmée pour ce
              compte ; la fiche reste consultable pour référence.
            </p>
          </div>
        )}

        {scoring.fermeture_candidate && !scoring.est_ferme && (
          <div className="rounded-2xl border border-violet-200 bg-violet-50 p-4 text-violet-800">
            <p className="font-semibold">Compte à vérifier</p>

            <p className="mt-1 text-sm">
              {scoring.fermeture}. Le compte reste ouvert et relançable : une
              confirmation humaine est nécessaire avant toute fermeture.
            </p>
          </div>
        )}

        {scoring.activite_ailleurs && !scoring.est_ferme && (
          <div className="rounded-2xl border border-cyan-200 bg-cyan-50 p-4 text-cyan-800">
            <p className="font-semibold">Publie ailleurs</p>

            <p className="mt-1 text-sm">
              Une activité récente a été retrouvée ailleurs : le compte n'est
              pas fermé et sort de la file de vérification. C'est une
              opportunité de reconquête.
            </p>
          </div>
        )}

        {crm.pertes.length > 0 && (
          <div className="bg-red-50 border border-red-200 rounded-2xl p-4 text-red-700">
            <p className="font-semibold">
              {scoring.est_ferme ? "Fermeture confirmée" : "Compte déclaré perdu"}
            </p>

            <p className="text-sm mt-1">
              {formatDateFr(crm.pertes[0].loss_date)} —{" "}
              {crm.pertes[0].reason}
            </p>
          </div>
        )}

        {/* KPIs d'activité + RFM */}
        <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
          <div className="rounded-2xl bg-white p-4 shadow-sm sm:p-5">
            <p className="text-sm text-slate-500">Offres d'emploi</p>
            <p className="text-3xl font-bold">{volumes.total_jobs}</p>
          </div>

          <div className="rounded-2xl bg-white p-4 shadow-sm sm:p-5">
            <p className="text-sm text-slate-500">Appels d'offres</p>
            <p className="text-3xl font-bold">{volumes.total_tenders}</p>
          </div>

          <div className="rounded-2xl bg-white p-4 shadow-sm sm:p-5">
            <p className="text-sm text-slate-500">Interactions</p>
            <p className="text-3xl font-bold">
              {volumes.total_interactions}
            </p>
          </div>

          <div className="rounded-2xl bg-white p-4 shadow-sm sm:p-5">
            <InfoTooltip
              label="Comprendre le score RFM"
              trigger={<span className="text-sm text-slate-500">Score RFM</span>}
            >
              <span className="block">
                <b>R</b> — Récence : jours depuis la dernière publication
              </span>
              <span className="block">
                <b>F</b> — Fréquence : nombre d'interactions
              </span>
              <span className="block">
                <b>M</b> — Montant : valeur estimée en FCFA
              </span>
              <span className="mt-1 block text-slate-300">
                Chaque axe est noté de 1 à 5, pour un total de 3 à 15. Plus le
                score est haut, plus le compte est récent, actif et rentable.
              </span>
            </InfoTooltip>
            <p className="text-3xl font-bold">
              {scoring.rfm_score}
              <span className="text-base font-medium text-slate-400">
                /15
              </span>
            </p>
            <p className="text-xs text-slate-500 mt-1">
              R {scoring.recency_score} · F {scoring.frequency_score} · M{" "}
              {scoring.monetary_score}
            </p>
          </div>
        </div>

        {/* Santé du compte : segment, churn, raison codes */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="bg-white rounded-2xl p-6 shadow-sm lg:col-span-2">
            <h2 className="text-xl font-semibold mb-4 flex items-center gap-2">
              <HeartPulse size={20} aria-hidden="true" className="text-danger" />
              Santé du compte
            </h2>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              <div className="bg-slate-50 rounded-xl p-4">
                <p className="text-sm text-slate-500">Segment RFM</p>
                <p className="text-2xl font-bold mt-1">
                  {scoring.segment}
                </p>
                <p className="text-xs text-slate-400 mt-1">
                  Valeur historique (récence, fréquence, montant)
                </p>
              </div>

              <div className="bg-slate-50 rounded-xl p-4">
                <p className="text-sm text-slate-500">
                  Risque de churn
                </p>
                <p
                  className={`text-2xl font-bold mt-1 ${churnColor(scoring.predicted_churn)}`}
                >
                  {scoring.predicted_churn}
                  <span className="text-base font-medium text-slate-400">
                    /100
                  </span>
                </p>

                <div className="w-full bg-slate-200 rounded-full h-2 mt-2">
                  <div
                    className={`h-2 rounded-full ${churnBarColor(scoring.predicted_churn)}`}
                    style={{
                      width: `${Math.min(100, Math.max(0, scoring.predicted_churn))}%`,
                    }}
                  />
                </div>

                <p className="text-xs text-slate-400 mt-1">
                  Indice de récence (silence actuel), pas une probabilité
                </p>
              </div>

              <div className="bg-slate-50 rounded-xl p-4">
                <p className="text-sm text-slate-500">Priorité</p>
                <p className="text-2xl font-bold mt-1">
                  {scoring.priority}
                </p>
                <p className="text-sm text-slate-500 mt-1">
                  {scoring.action}
                </p>
                <p className="text-xs text-slate-400 mt-1">
                  Urgence commerciale, pas un segment
                </p>
              </div>

              <div className="bg-slate-50 rounded-xl p-4">
                <p className="text-sm text-slate-500">Rythme de publication</p>
                <p className="text-2xl font-bold mt-1">
                  {scoring.rythme_jours !== null
                    ? `${scoring.rythme_jours} j`
                    : "—"}
                </p>
                <p className="text-xs text-slate-400 mt-1">
                  Cycle habituel entre deux publications
                </p>
                <p className="text-sm text-slate-600 mt-2">
                  Silence actuel :{" "}
                  <b>{scoring.silence_norme.toFixed(1)}×</b> le cycle
                </p>
                {scoring.rythme_depasse && (
                  <p className="mt-1 inline-flex rounded-full bg-red-100 px-2 py-0.5 text-xs font-semibold text-red-700">
                    Rythme dépassé
                  </p>
                )}
              </div>
            </div>

            <h3 className="text-sm font-semibold text-slate-500 mt-6 mb-2">
              Raisons du score
            </h3>

            <ul className="space-y-2">
              {scoring.raisons.map((raison) => (
                <li
                  key={raison}
                  className="flex items-start gap-2 text-sm text-slate-700"
                >
                  <span className="text-blue-600 mt-0.5">•</span>
                  {raison}
                </li>
              ))}
            </ul>
          </div>

          <div className="bg-white rounded-2xl p-6 shadow-sm">
            <h2 className="text-xl font-semibold mb-4 flex items-center gap-2">
              <Wallet size={20} aria-hidden="true" className="text-accent" />
              Valeur
            </h2>

            <div className="space-y-4">
              <div>
                <p className="text-sm text-slate-500">CA estimé</p>
                <p className="text-2xl font-bold">
                  {formatCompactFcfa(valeur.ca_estime)}
                </p>
                <p className="text-xs text-slate-400">
                  {formatFcfa(valeur.ca_estime)}
                </p>
              </div>

              <div>
                <p className="text-sm text-slate-500">Part des AO</p>
                <p className="text-2xl font-bold">{valeur.part_ao} %</p>
              </div>

              <div>
                <p className="text-sm text-slate-500">Rang portefeuille</p>
                <p className="text-2xl font-bold">
                  {valeur.rang_portefeuille}
                </p>
              </div>
            </div>
          </div>
        </div>

        {/* Informations clés */}
        <div className="bg-white rounded-2xl p-6 shadow-sm">
          <h2 className="text-xl font-semibold mb-4">Informations Clés</h2>

          <div className="grid grid-cols-2 md:grid-cols-4 gap-6">
            <div>
              <p className="text-slate-500">Première activité</p>
              <p className="font-medium">
                {formatDateFr(identite.premiere_activite)}
              </p>
            </div>

            <div>
              <p className="text-slate-500">Dernière activité</p>
              <p className="font-medium">
                {formatDateFr(identite.derniere_activite)}
              </p>
            </div>

            <div>
              <p className="text-slate-500">Jours d'inactivité</p>
              <p className="font-medium">{identite.jours_inactivite}</p>
            </div>

            <div>
              <p className="text-slate-500">Statut</p>
              <p className="font-medium">{relation.statut}</p>
            </div>

            <div>
              <p className="text-slate-500">Dernier contact</p>
              <p className="font-medium">
                {relation.jours_depuis_contact === null
                  ? "Aucun enregistré"
                  : `Il y a ${relation.jours_depuis_contact} j`}
              </p>
            </div>

            <div>
              <p className="text-slate-500">Touches sur 90 j</p>
              <p className="font-medium">{relation.touches_90j}</p>
            </div>

            <div>
              <p className="text-slate-500">Taux de réponse</p>
              <p className="font-medium">{relation.taux_reponse} %</p>
            </div>

            <div>
              <p className="text-slate-500">Dernière action CRM</p>
              <p className="font-medium">
                {relation.derniere_action
                  ? formatDateTimeFr(relation.derniere_action)
                  : "Aucune"}
              </p>
            </div>
          </div>
        </div>

        {/* Analyse IA */}
        <div className="bg-white rounded-2xl p-6 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
            <h2 className="text-xl font-semibold flex items-center gap-2">
              <Sparkles size={20} aria-hidden="true" className="text-accent" />
              Analyse — opportunité de réactivation
            </h2>

            <Badge tone="info">Confiance {insight.confiance}</Badge>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="bg-slate-50 rounded-xl p-4">
              <p className="text-sm font-semibold text-slate-500">
                Constat
              </p>
              <p className="text-sm mt-2">{insight.constat}</p>
            </div>

            <div className="bg-slate-50 rounded-xl p-4">
              <p className="text-sm font-semibold text-slate-500">
                Cause
              </p>
              <p className="text-sm mt-2">{insight.cause}</p>
            </div>

            <div className="bg-blue-50 rounded-xl p-4">
              <p className="text-sm font-semibold text-blue-700">
                Recommandation
              </p>
              <p className="text-sm mt-2">{insight.recommandation}</p>
            </div>
          </div>
        </div>

        {/* Action recommandée */}
        <div className="bg-white rounded-2xl p-6 shadow-sm">
          <h2 className="text-xl font-semibold mb-4 flex items-center gap-2">
            <Sparkles size={20} aria-hidden="true" className="text-accent" />
            Action recommandée
          </h2>

          <motion.div
            whileHover={{ y: -2, scale: 1.03 }}
            whileTap={{ scale: 0.98 }}
            className="inline-flex items-center gap-2 px-5 py-3 rounded-full bg-danger-dim text-red-700 font-medium shadow-sm"
          >
            <Phone size={16} aria-hidden="true" />
            <span>{scoring.action}</span>
          </motion.div>
        </div>

        {/* Historique d'activité */}
        <div className="bg-white rounded-2xl p-6 shadow-sm">
          <h2 className="text-xl font-semibold mb-6 flex items-center gap-2">
            <TrendingUp size={20} aria-hidden="true" className="text-accent" />
            Historique d'activité
          </h2>

          {history.length === 0 ? (
            <p className="text-sm text-slate-500 py-6 text-center">
              Aucun historique de publication disponible.
            </p>
          ) : (
            <ResponsiveContainer width="100%" height={350}>
              <BarChart data={history}>
                <XAxis dataKey="annee" />
                <YAxis />
                <Tooltip />
                <Legend />
                <Bar dataKey="jobs" fill="#6576ff" name="Jobs" />
                <Bar dataKey="tenders" fill="#f4bd0e" name="AO" />
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>

        {/* Activités récentes */}
        <div className="bg-white rounded-2xl p-6 shadow-sm">
          <h2 className="text-xl font-semibold mb-6 flex items-center gap-2">
            <FileText size={20} aria-hidden="true" className="text-accent" />
            Activités Récentes
          </h2>

          <p className="text-sm text-slate-500 mb-4">
            {activities.length} activités détectées
          </p>

          {compact ? (
            <ul className="divide-y divide-slate-100">
              {activities.length === 0 && (
                <li className="py-2 text-sm text-slate-500">
                  Aucune activité récente détectée.
                </li>
              )}

              {activities.map((row, index) => (
                <li key={index} className="py-3 first:pt-0 last:pb-0">
                  <div className="flex items-start justify-between gap-3">
                    <p className="min-w-0 break-words font-medium">
                      {row.titre}
                    </p>

                    <Badge tone={row.type === "Job" ? "info" : "warning"}>
                      {row.type}
                    </Badge>
                  </div>

                  <p className="mt-1 text-xs text-slate-500">
                    {row.date_publication_date}
                  </p>
                </li>
              ))}
            </ul>
          ) : (
            <DataTable
              columns={activityColumns}
              data={activities}
              pagination
              paginationPerPage={5}
              paginationRowsPerPageOptions={[5, 10, 20]}
              highlightOnHover
              striped
              responsive
              noDataComponent="Aucune activité récente détectée."
            />
          )}
        </div>

        {/* Historique des actions CRM */}
        <div className="bg-white rounded-2xl p-6 shadow-sm">
          <h2 className="text-xl font-semibold mb-4">
            Historique des Actions
          </h2>

          {actionError && (
            <p className="text-sm text-red-600 mb-3">{actionError}</p>
          )}

          <div className="bg-white rounded-xl p-4">
            <button
              onClick={() => setShowActionModal(true)}
              className="bg-danger text-white px-4 py-2 rounded-xl transition hover:opacity-90"
            >
              Marquer comme traité
            </button>

            <div className="mt-4">
              {compact ? (
                <ul className="divide-y divide-slate-100">
                  {crm.actions.length === 0 && (
                    <li className="py-2 text-sm text-slate-500">
                      Aucune action enregistrée pour ce compte.
                    </li>
                  )}

                  {crm.actions.map((row, index) => (
                    <li key={index} className="py-3 first:pt-0 last:pb-0">
                      <div className="flex items-start justify-between gap-3">
                        <p className="min-w-0 text-sm text-slate-600">
                          {formatDateTimeFr(row.action_date)} · {row.channel}
                        </p>

                        <Badge tone={resultTone(row.result)}>
                          {row.result}
                        </Badge>
                      </div>

                      {row.notes && (
                        <p className="mt-1 text-sm text-slate-500">{row.notes}</p>
                      )}
                    </li>
                  ))}
                </ul>
              ) : (
                <DataTable
                  columns={historyColumns}
                  data={crm.actions}
                  pagination
                  dense
                  responsive
                  noDataComponent="Aucune action enregistrée pour ce compte."
                />
              )}
            </div>
          </div>
        </div>

        {/* Notes CRM — bouton réparé */}
        <div className="bg-white rounded-2xl p-6 shadow-sm">
          <h2 className="text-xl font-semibold mb-4">Notes CRM</h2>

          <div className="bg-white rounded-xl p-4">
            <textarea
              className="w-full border rounded-xl p-3 mb-3"
              rows={4}
              placeholder="Décrire l'échange, l'obstacle ou le prochain pas…"
              value={newNote}
              onChange={(e) => setNewNote(e.target.value)}
            />

            {noteError && (
              <p className="text-sm text-red-600 mb-3">{noteError}</p>
            )}

            <div className="flex items-center gap-3">
              <motion.button
                onClick={addNote}
                disabled={noteSaving || !newNote.trim()}
                whileHover={{ y: -2, scale: 1.02 }}
                whileTap={{ scale: 0.97 }}
                transition={{ duration: 0.15 }}
                className="bg-accent text-white px-5 py-3 rounded-full shadow-sm transition hover:bg-accent-dark disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {noteSaving ? "Enregistrement…" : "Ajouter une note"}
              </motion.button>

              <span className="text-xs text-slate-400">
                Auteur : {AUTEUR_DEFAUT}
              </span>
            </div>
          </div>

          <div className="space-y-3 mt-6">
            {crm.notes.length === 0 && (
              <div className="bg-slate-50 rounded-xl p-4 text-sm text-slate-500">
                Aucune note enregistrée.
              </div>
            )}

            {crm.notes.map((note, index) => (
              <div key={index} className="bg-slate-50 rounded-xl p-4">
                <p className="font-medium">{note.auteur}</p>

                <p className="text-sm text-slate-500">
                  {formatDateTimeFr(note.note_date)}
                </p>

                <p className="mt-2">{note.note}</p>
              </div>
            ))}
          </div>
        </div>

        {/* Campagnes */}
        <div className="bg-white rounded-2xl p-6 shadow-sm">
          <h2 className="text-xl font-semibold mb-4 flex items-center gap-2">
            <Mail size={20} aria-hidden="true" className="text-accent" />
            Campagnes
          </h2>

          <p className="text-sm text-slate-500 mb-4">
            {crm.campagnes.length} campagne
            {crm.campagnes.length > 1 ? "s" : ""} envoyée
            {crm.campagnes.length > 1 ? "s" : ""} à ce compte.
          </p>

          {crm.campagnes.length === 0 ? (
            <p className="text-sm text-slate-500 py-4">
              Aucune campagne n'a encore été envoyée à ce compte.
            </p>
          ) : compact ? (
            <ul className="divide-y divide-slate-100">
              {crm.campagnes.map((row, index) => (
                <li key={index} className="py-3 first:pt-0 last:pb-0">
                  <div className="flex items-start justify-between gap-3">
                    <p className="min-w-0 break-words font-medium">
                      {row.campaign_name}
                    </p>

                    <Badge tone="neutral">{row.status || "—"}</Badge>
                  </div>

                  <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
                    <span>{formatDateFr(row.send_date)}</span>
                    {row.channel && <span>· {row.channel}</span>}
                    <span>· {Number(row.opened ?? 0)} ouvertures</span>
                    <span>· {Number(row.clicked ?? 0)} clics</span>
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <DataTable
              columns={campaignColumns}
              data={crm.campagnes}
              pagination
              paginationPerPage={5}
              dense
              responsive
              noDataComponent="Aucune campagne."
            />
          )}
        </div>

        {/* Pertes */}
        <div className="bg-white rounded-2xl p-6 shadow-sm">
          <h2 className="text-xl font-semibold mb-4 flex items-center gap-2">
            <Ban size={20} aria-hidden="true" className="text-danger" />
            Pertes déclarées
          </h2>

          {crm.pertes.length === 0 ? (
            <p className="text-sm text-slate-500">
              Aucune perte documentée pour ce compte.
            </p>
          ) : (
            <ul className="space-y-3">
              {crm.pertes.map((perte, index) => (
                <li
                  key={index}
                  className="border-t pt-3 first:border-t-0 first:pt-0"
                >
                  <p className="font-medium">{perte.reason}</p>

                  <p className="text-sm text-slate-500">
                    Déclarée le {formatDateFr(perte.loss_date)}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      {/* Modale d'action CRM */}
      {showActionModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-2xl bg-white p-6">
            <h2 className="text-xl font-bold mb-4 flex items-center gap-2">
              <ClipboardList size={20} aria-hidden="true" />
              Nouvelle Action
            </h2>

            <div className="space-y-4">
              <div>
                <label className="block mb-2">Canal</label>

                <select
                  value={channel}
                  onChange={(e) => setChannel(e.target.value)}
                  className="w-full border rounded-xl p-3"
                >
                  <option>Téléphone</option>
                  <option>Email</option>
                  <option>Réunion</option>
                </select>
              </div>

              <div>
                <label className="block mb-2">Résultat</label>

                <select
                  value={result}
                  onChange={(e) => setResult(e.target.value)}
                  className="w-full border rounded-xl p-3"
                >
                  <option>En attente</option>
                  <option>Réponse positive</option>
                  <option>Pas de réponse</option>
                  <option>À relancer</option>
                </select>
              </div>

              <div>
                <label className="block mb-2">Commentaire</label>

                <textarea
                  rows={4}
                  value={comment}
                  onChange={(e) => setComment(e.target.value)}
                  className="w-full border rounded-xl p-3"
                />
              </div>
            </div>

            {actionError && (
              <p className="text-sm text-red-600 mt-3">{actionError}</p>
            )}

            <div className="flex justify-end gap-3 mt-6">
              <button
                onClick={() => setShowActionModal(false)}
                disabled={actionSaving}
                className="px-4 py-2 rounded-xl bg-gray-100 disabled:opacity-50"
              >
                Annuler
              </button>

              <button
                onClick={saveAction}
                disabled={actionSaving}
                className="px-4 py-2 rounded-xl bg-danger text-white transition hover:opacity-90 disabled:opacity-50"
              >
                {actionSaving ? "Enregistrement…" : "Enregistrer"}
              </button>
            </div>
          </div>
        </div>
      )}
    </MainLayout>
  );
}
