import { useEffect, useMemo, useState } from "react";
import axios from "axios";
import { Link } from "react-router-dom";
import {
  Activity,
  Banknote,
  BarChart3,
  Briefcase,
  CalendarDays,
  ChevronDown,
  ChevronUp,
  GripVertical,
  MoreHorizontal,
  Pin,
  Plus,
  RotateCcw,
  Search,
  X,
} from "lucide-react";

import MainLayout from "../layouts/MainLayout";
import Spinner from "../components/ui/Spinner";
import { apiUrl } from "../lib/api";
import { DEMO_MODE } from "../lib/demo";
import { formatCompactFcfa, formatFcfa } from "../components/risk/formatters";
import "./contrats.css";

interface Contrat {
  id: number;
  nom_contrat: string;
  organisation: string;
  type: string;
  objet: string;
  confidentiel: boolean;
  date_debut: string | null;
  date_fin: string | null;
  jobs_3ans: number;
  tenders_3ans: number;
  jobs_12m: number;
  tenders_12m: number;
  valeur_estimee: number;
  source_valeur: string;
  statut: string;
  note: string | null;
  jours_restants: number | null;
  taux_consommation: number | null;
  sous_consommation: boolean;
  sur_consommation: boolean;
  archive: boolean;
}

interface SansContrat {
  organisation: string;
  total_interactions: number;
  derniere_activite: string | null;
}

const STATUT_LABEL: Record<string, string> = {
  actif: "En cours",
  expire: "Expiré",
  renouvele: "Renouvelé",
  resilie: "Résilié",
};

const GROUPES_ORDRE: { statut: string; label: string }[] = [
  { statut: "actif", label: "En cours" },
  { statut: "expire", label: "Expirés" },
  { statut: "renouvele", label: "Renouvelés" },
  { statut: "resilie", label: "Résiliés" },
];

const TYPE_LABEL: Record<string, string> = {
  abonnement: "Abonnement",
  a_la_publication: "À la publication",
};

function dotClass(c: Contrat): string {
  if (c.statut === "renouvele" || c.statut === "resilie") return "ok";
  const jours = c.jours_restants;
  if (jours === null) return "ok";
  if (jours < 0) return "ko";
  if (jours <= 90) return "warn";
  return "ok";
}

function countLabel(c: Contrat): string {
  if (c.statut === "renouvele") return "renouvelé";
  if (c.statut === "resilie") return "résilié";
  const jours = c.jours_restants;
  if (jours === null) return "—";
  if (jours < 0) return "expiré";
  return `J-${jours}`;
}

function echeanceTexte(c: Contrat): string {
  if (c.statut === "renouvele") return "Renouvelé";
  if (c.statut === "resilie") return "Résilié";
  const jours = c.jours_restants;
  if (jours === null) return "Sans date";
  if (jours < 0) return `Expiré depuis ${Math.abs(jours)} j`;
  return `Dans ${jours} j`;
}

function formatDateFr(value: string | null): string {
  if (!value) return "—";
  const [annee, mois, jour] = value.slice(0, 10).split("-");
  if (!annee || !mois || !jour) return value;
  return `${jour}/${mois}/${annee}`;
}

/** D3K `toISODate`. */
function toISODate(value: string | null): string {
  if (!value) return "";
  const trimmed = value.trim();
  const iso = /^\d{4}-\d{2}-\d{2}/.exec(trimmed);
  if (iso) return trimmed.slice(0, 10);
  const date = new Date(trimmed);
  if (Number.isNaN(date.getTime())) return "";
  return `${String(date.getFullYear()).padStart(4, "0")}-${String(
    date.getMonth() + 1,
  ).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

/** D3K `addMonths`, fin de mois clampé. */
function addMonths(value: string, months: number): string {
  const iso = toISODate(value);
  if (!iso) return "";
  if (!Number.isInteger(months) || months <= 0) return "";

  const [year, month, day] = iso.split("-").map(Number);
  if (!year || !month || !day) return "";

  const target = new Date(Date.UTC(year, month - 1 + months, 1));
  const lastDay = new Date(
    Date.UTC(target.getUTCFullYear(), target.getUTCMonth() + 1, 0),
  ).getUTCDate();
  const safeDay = Math.min(day, lastDay);

  return [
    String(target.getUTCFullYear()).padStart(4, "0"),
    String(target.getUTCMonth() + 1).padStart(2, "0"),
    String(safeDay).padStart(2, "0"),
  ].join("-");
}

/** D3K `daysLeft`. */
function daysLeft(value: string | null): number | null {
  const iso = toISODate(value);
  if (!iso) return null;
  const [year, month, day] = iso.split("-").map(Number);
  const target = Date.UTC(year, month - 1, day);
  const now = new Date();
  const today = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
  return Math.round((target - today) / 86400000);
}

/** D3K `renewalBaseDate`. */
function renewalBaseDate(expiresAt: string | null): string {
  const iso = toISODate(expiresAt);
  if (!iso) throw new Error("La date d'expiration du contrat est invalide.");
  const stillValid = (daysLeft(iso) ?? -1) >= 0;
  if (stillValid) return iso;
  const now = new Date();
  return `${String(now.getFullYear()).padStart(4, "0")}-${String(
    now.getMonth() + 1,
  ).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
}

/** D3K `suggestRenewalDate`. */
function suggestRenewalDate(expiresAt: string | null, months: number): string {
  const base = renewalBaseDate(expiresAt);
  return base ? addMonths(base, months) : "";
}

/** D3K `formatDuration`. */
function formatDuration(months: number): string {
  if (months === 12) return "1 an";
  if (months === 24) return "2 ans";
  if (months === 36) return "3 ans";
  if (months === 6) return "6 mois";
  return `${months} mois`;
}

/** Contrat expiré ou bientôt expiré, non résilié/rénové, non archivé. */
function canRenew(c: Contrat): boolean {
  if (c.archive) return false;
  if (c.statut === "renouvele" || c.statut === "resilie") return false;
  if (!c.date_fin) return false;
  const jours = c.jours_restants;
  if (jours === null) return false;
  return jours <= 90;
}

const RENEWAL_DURATIONS = [
  { months: 12, label: "+1 an" },
  { months: 6, label: "+6 mois" },
  { months: 24, label: "+2 ans" },
  { months: 36, label: "+3 ans" },
] as const;

const ORDER_KEY = "segmentai.contrats.order.v1";

interface StoredOrder {
  pinned: string[];
  order: Record<string, string[]>;
}

function readOrder(): StoredOrder {
  try {
    const raw = localStorage.getItem(ORDER_KEY);
    if (!raw) return { pinned: [], order: {} };
    const parsed = JSON.parse(raw) as Partial<StoredOrder>;
    return {
      pinned: Array.isArray(parsed.pinned) ? parsed.pinned : [],
      order:
        parsed.order && typeof parsed.order === "object" ? parsed.order : {},
    };
  } catch {
    return { pinned: [], order: {} };
  }
}

type View = "contrats" | "archives" | "sanscontrat";

interface FormState {
  nom_contrat: string;
  organisation: string;
  type: string;
  objet: string;
  confidentiel: boolean;
  date_debut: string;
  date_fin: string;
  statut: string;
  note: string;
}

const EMPTY_FORM: FormState = {
  nom_contrat: "",
  organisation: "",
  type: "abonnement",
  objet: "sponsoring",
  confidentiel: false,
  date_debut: "",
  date_fin: "",
  statut: "actif",
  note: "",
};

export default function Contrats() {
  const [contrats, setContrats] = useState<Contrat[]>([]);
  const [sansContrat, setSansContrat] = useState<SansContrat[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<View>("contrats");
  const [query, setQuery] = useState("");
  const [selection, setSelection] = useState<string | null>(null);
  const [prospect, setProspect] = useState<string | null>(null);
  const [stored, setStored] = useState<StoredOrder>(readOrder);
  const [dragging, setDragging] = useState<{ statut: string; index: number } | null>(null);
  const [dragOver, setDragOver] = useState<{ statut: string; index: number } | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);

  // Renouvellement D3K (POST humain, pas automatique)
  const [renewalOpen, setRenewalOpen] = useState(false);
  const [renewalMonths, setRenewalMonths] = useState(12);
  const [renewalSaving, setRenewalSaving] = useState(false);
  const [renewalError, setRenewalError] = useState<string | null>(null);

  // Modal (création / édition)
  const [modal, setModal] = useState<null | { mode: "create" } | { mode: "edit"; contrat: Contrat }>(null);
  const [form, setForm] = useState<FormState>(EMPTY_FORM);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const reload = async () => {
    setLoading(true);
    setError(null);
    const [contratsRes, sansRes] = await Promise.allSettled([
      axios.get<Contrat[]>(apiUrl("/api/contrats")),
      axios.get<SansContrat[]>(apiUrl("/api/contrats/sans-contrat")),
    ]);

    if (contratsRes.status === "fulfilled") {
      setContrats(contratsRes.value.data);
    } else {
      setError("Impossible de charger les contrats.");
    }
    if (sansRes.status === "fulfilled") {
      setSansContrat(sansRes.value.data);
      setProspect(sansRes.value.data[0]?.organisation ?? null);
    }
    setLoading(false);
  };

  useEffect(() => {
    reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    try {
      localStorage.setItem(
        ORDER_KEY,
        JSON.stringify({ pinned: stored.pinned, order: stored.order }),
      );
    } catch {
      /* localStorage indisponible : on continue en mémoire */
    }
  }, [stored]);

  const pinned = useMemo(() => new Set(stored.pinned), [stored.pinned]);

  const actifs = useMemo(() => contrats.filter((c) => !c.archive), [contrats]);
  const archives = useMemo(() => contrats.filter((c) => c.archive), [contrats]);

  const affiches = useMemo(() => {
    const recherche = query.trim().toLowerCase();
    return [...actifs]
      .sort((a, b) => {
        const da = a.jours_restants ?? Number.MAX_SAFE_INTEGER;
        const db = b.jours_restants ?? Number.MAX_SAFE_INTEGER;
        return da - db;
      })
      .filter((c) => !recherche || c.organisation.toLowerCase().includes(recherche));
  }, [actifs, query]);

  const sortGroup = (statut: string, items: Contrat[]): Contrat[] => {
    const keys = stored.order[statut] ?? [];
    const byKey = new Map(items.map((c) => [c.nom_contrat, c]));
    const pinnedKeys = keys.filter((k) => pinned.has(k) && byKey.has(k));
    const normalKeys = keys.filter((k) => !pinned.has(k) && byKey.has(k));
    const remaining = items.filter((c) => !keys.includes(c.nom_contrat));
    return [
      ...pinnedKeys.map((k) => byKey.get(k)!),
      ...normalKeys.map((k) => byKey.get(k)!),
      ...remaining,
    ];
  };

  const groupes = useMemo(
    () =>
      GROUPES_ORDRE.map(({ statut, label }) => ({
        statut,
        label,
        items: affiches.filter((c) => c.statut === statut),
      })).filter((groupe) => groupe.items.length > 0),
    [affiches],
  );

  const selectionContrat =
    contrats.find((c) => c.nom_contrat === selection) ?? null;

  const prospectClient =
    sansContrat.find((s) => s.organisation === prospect) ?? null;

  function togglePin(nom: string) {
    setStored((s) => ({
      ...s,
      pinned: s.pinned.includes(nom)
        ? s.pinned.filter((k) => k !== nom)
        : [nom, ...s.pinned],
    }));
  }

  function moveItem(statut: string, ordered: Contrat[], from: number, to: number) {
    if (from === to) return;
    const keys = ordered.map((c) => c.nom_contrat);
    const [moved] = keys.splice(from, 1);
    keys.splice(to, 0, moved);
    setStored((s) => ({ ...s, order: { ...s.order, [statut]: keys } }));
  }

  function openCreate() {
    setForm(EMPTY_FORM);
    setFormError(null);
    setModal({ mode: "create" });
  }

  function openEdit(contrat: Contrat) {
    setForm({
      nom_contrat: contrat.nom_contrat,
      organisation: contrat.organisation,
      type: contrat.type,
      objet: contrat.objet,
      confidentiel: contrat.confidentiel,
      date_debut: contrat.date_debut ?? "",
      date_fin: contrat.date_fin ?? "",
      statut: contrat.statut,
      note: contrat.note ?? "",
    });
    setFormError(null);
    setMenuOpen(false);
    setModal({ mode: "edit", contrat });
  }

  async function save() {
    setSaving(true);
    setFormError(null);

    const payload = {
      nom_contrat: form.nom_contrat.trim(),
      organisation: form.organisation.trim(),
      type: form.type,
      objet: form.objet,
      confidentiel: form.confidentiel,
      date_debut: form.date_debut || null,
      date_fin: form.date_fin || null,
      statut: form.statut,
      note: form.note || null,
    };

    try {
      if (modal?.mode === "create") {
        const res = await axios.post<Contrat>(apiUrl("/api/contrats"), payload);
        setSelection(res.data.nom_contrat);
        setView("contrats");
      } else if (modal?.mode === "edit") {
        const res = await axios.patch<Contrat>(
          apiUrl(`/api/contrats/${modal.contrat.id}`),
          payload,
        );
        setSelection(res.data.nom_contrat);
      }
      setModal(null);
      await reload();
    } catch (err) {
      setFormError(
        axios.isAxiosError(err)
          ? (err.response?.data as { detail?: string } | undefined)?.detail ??
              "Impossible d'enregistrer le contrat."
          : "Impossible d'enregistrer le contrat.",
      );
    } finally {
      setSaving(false);
    }
  }

  async function archive(contrat: Contrat, archiveFlag: boolean) {
    setMenuOpen(false);
    try {
      const res = await axios.post<Contrat>(
        apiUrl(`/api/contrats/${contrat.id}/archive`),
        { archive: archiveFlag },
      );
      setSelection(res.data.nom_contrat);
      await reload();
    } catch {
      setError("Impossible d'archiver le contrat.");
    }
  }

  async function renew(contrat: Contrat, months: number) {
    setRenewalSaving(true);
    setRenewalError(null);

    try {
      const res = await axios.post<{ contrat?: Contrat }>(
        apiUrl(`/api/contrats/${contrat.id}/renouvellement`),
        { months },
      );
      const updated = res.data.contrat;
      if (updated?.nom_contrat) setSelection(updated.nom_contrat);
      else setSelection(contrat.nom_contrat);
      setRenewalOpen(false);
      await reload();
    } catch (err) {
      setRenewalError(
        axios.isAxiosError(err)
          ? (err.response?.data as { detail?: string } | undefined)?.detail ??
              "Impossible de renouveler le contrat."
          : "Impossible de renouveler le contrat.",
      );
    } finally {
      setRenewalSaving(false);
    }
  }

  const inputCls =
    "w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-accent focus:ring-2 focus:ring-accent/20";

  // D3K renewal summary.
  const renewalCurrentDays =
    selectionContrat?.date_fin ? daysLeft(selectionContrat.date_fin) : null;
  const renewalExpired = (renewalCurrentDays ?? 0) < 0;
  let renewalBase = "";
  let renewalPreview = "";

  if (selectionContrat?.date_fin) {
    try {
      renewalBase = renewalBaseDate(selectionContrat.date_fin);
      renewalPreview = suggestRenewalDate(
        selectionContrat.date_fin,
        renewalMonths,
      );
    } catch {
      renewalBase = "";
      renewalPreview = "";
    }
  }

  const renewalInvalid =
    !selectionContrat?.date_fin ||
    !renewalPreview ||
    renewalPreview === toISODate(selectionContrat.date_fin);
  const renewalNextDays = renewalPreview ? daysLeft(renewalPreview) : null;
  const renewalValid = !renewalInvalid && renewalNextDays !== null;

  return (
    <MainLayout>
      <div className="notion-clients">
        <div className="page">
          <div className="page-head">
            <div>
              <h1>Contrats</h1>
              <p className="sub">
                Sélectionnez un contrat pour consulter son détail · valeurs
                estimées
              </p>
            </div>
            <div className="head-actions">
              {!DEMO_MODE && (
                <button type="button" className="btn primary" onClick={openCreate}>
                  <Plus size={14} />
                  Nouveau contrat
                </button>
              )}
            </div>
          </div>

          {error && (
            <div className="mb-4 rounded-lg bg-red-50 border border-red-200 text-red-700 text-sm p-3">
              {error}
            </div>
          )}

          <div className="split">
            {/* ===== LISTE ===== */}
            <div className="list-panel">
              <div className="list-top">
                <div className="view-switch btn-group" role="group" aria-label="Vue des contrats">
                  <button
                    type="button"
                    className={`btn${view === "contrats" ? " primary" : ""}`}
                    aria-pressed={view === "contrats"}
                    onClick={() => setView("contrats")}
                  >
                    Contrats
                    <span className="count">{actifs.length}</span>
                  </button>
                  <button
                    type="button"
                    className={`btn${view === "archives" ? " primary" : ""}`}
                    aria-pressed={view === "archives"}
                    onClick={() => setView("archives")}
                  >
                    Archivés
                    <span className="count">{archives.length}</span>
                  </button>
                  <button
                    type="button"
                    className={`btn${view === "sanscontrat" ? " primary" : ""}`}
                    aria-pressed={view === "sanscontrat"}
                    onClick={() => setView("sanscontrat")}
                  >
                    Sans contrat
                    <span className="count">{sansContrat.length}</span>
                  </button>
                </div>

                {view !== "sanscontrat" && (
                  <div className="search">
                    <Search />
                    <input
                      type="text"
                      placeholder="Rechercher…"
                      value={query}
                      onChange={(event) => setQuery(event.target.value)}
                    />
                  </div>
                )}
              </div>

              <div className="list-scroll">
                {loading && <div className="flex items-center gap-3 p-4 text-slate-500"><Spinner size="sm" decorative />Chargement…</div>}

                {!loading && view === "sanscontrat" && (
                  <div>
                    {sansContrat.length === 0 && (
                      <p className="p-4 text-slate-500">Aucun prospect.</p>
                    )}
                    {sansContrat.map((client) => (
                      <div
                        className={`list-item${prospect === client.organisation ? " active" : ""}`}
                        key={client.organisation}
                        onClick={() => setProspect(client.organisation)}
                      >
                        <span className="li-name">{client.organisation}</span>
                        <span className="li-count">
                          {client.total_interactions} interactions
                        </span>
                        <span className="li-dot ok" aria-hidden="true" />
                      </div>
                    ))}
                  </div>
                )}

                {!loading && view === "archives" && (
                  <div>
                    {archives.length === 0 && (
                      <p className="p-4 text-slate-500">Aucun contrat archivé.</p>
                    )}
                    {archives.map((contrat) => (
                      <div
                        className={`list-item${selection === contrat.nom_contrat ? " active" : ""}`}
                        key={contrat.nom_contrat}
                        onClick={() => setSelection(contrat.nom_contrat)}
                      >
                        <span className="li-name">{contrat.organisation}</span>
                        <span className="li-count">archivé</span>
                        <span className="li-dot ok" aria-hidden="true" />
                      </div>
                    ))}
                  </div>
                )}

                {!loading && view === "contrats" && affiches.length === 0 && (
                  <p className="p-4 text-slate-500">Aucun contrat.</p>
                )}

                {view === "contrats" &&
                  groupes.map((groupe) => {
                    const ordered = sortGroup(groupe.statut, groupe.items);
                    return (
                      <div className="list-group" key={groupe.statut}>
                        <div className="list-group-head">
                          {groupe.label}
                          <span className="line" />
                          <span>{ordered.length}</span>
                        </div>

                        {ordered.map((contrat, index) => {
                          const isActive = contrat.nom_contrat === selection;
                          const isPinned = pinned.has(contrat.nom_contrat);
                          const isDragging =
                            dragging?.statut === groupe.statut && dragging.index === index;
                          const isDropTarget =
                            dragOver?.statut === groupe.statut && dragOver.index === index;
                          const canMoveUp = index > 0;
                          const canMoveDown = index < ordered.length - 1;

                          return (
                            <div
                              key={contrat.nom_contrat}
                              className={`list-item${isActive ? " active" : ""}${
                                isPinned ? " is-pinned" : ""
                              }${isDragging ? " is-dragging" : ""}${
                                isDropTarget ? " is-drop-target" : ""
                              }`}
                              onClick={() => setSelection(contrat.nom_contrat)}
                              onDragOver={(event) => {
                                if (dragging && dragging.statut === groupe.statut) {
                                  event.preventDefault();
                                  if (!isDropTarget) {
                                    setDragOver({ statut: groupe.statut, index });
                                  }
                                }
                              }}
                              onDragLeave={(event) => {
                                const related = event.relatedTarget;
                                if (
                                  related instanceof Node &&
                                  event.currentTarget.contains(related)
                                ) {
                                  return;
                                }
                                if (isDropTarget) setDragOver(null);
                              }}
                              onDrop={(event) => {
                                event.preventDefault();
                                if (dragging && dragging.statut === groupe.statut) {
                                  moveItem(groupe.statut, ordered, dragging.index, index);
                                }
                                setDragging(null);
                                setDragOver(null);
                              }}
                            >
                              <span className="li-name">{contrat.organisation}</span>
                              <span className="li-count">{countLabel(contrat)}</span>
                              <span className={`li-dot ${dotClass(contrat)}`} aria-hidden="true" />
                              <span className="li-actions">
                                <button
                                  type="button"
                                  className={`li-action li-pin${isPinned ? " is-pinned" : ""}`}
                                  aria-pressed={isPinned}
                                  aria-label={
                                    isPinned
                                      ? `Désépingler ${contrat.organisation}`
                                      : `Épingler ${contrat.organisation}`
                                  }
                                  title={isPinned ? "Désépingler" : "Épingler en tête"}
                                  onClick={(event) => {
                                    event.stopPropagation();
                                    togglePin(contrat.nom_contrat);
                                  }}
                                >
                                  <Pin size={12} />
                                </button>
                                <button
                                  type="button"
                                  className="li-action"
                                  aria-label={`Monter ${contrat.organisation}`}
                                  title="Monter"
                                  disabled={!canMoveUp}
                                  onClick={(event) => {
                                    event.stopPropagation();
                                    if (canMoveUp) moveItem(groupe.statut, ordered, index, index - 1);
                                  }}
                                >
                                  <ChevronUp size={12} />
                                </button>
                                <button
                                  type="button"
                                  className="li-action"
                                  aria-label={`Descendre ${contrat.organisation}`}
                                  title="Descendre"
                                  disabled={!canMoveDown}
                                  onClick={(event) => {
                                    event.stopPropagation();
                                    if (canMoveDown) moveItem(groupe.statut, ordered, index, index + 1);
                                  }}
                                >
                                  <ChevronDown size={12} />
                                </button>
                                <span
                                  className="li-action li-drag"
                                  draggable
                                  title="Glisser pour réordonner"
                                  aria-hidden="true"
                                  onDragStart={(event) => {
                                    event.stopPropagation();
                                    event.dataTransfer.effectAllowed = "move";
                                    setDragging({ statut: groupe.statut, index });
                                  }}
                                  onDragEnd={() => {
                                    setDragging(null);
                                    setDragOver(null);
                                  }}
                                >
                                  <GripVertical size={12} />
                                </span>
                              </span>
                            </div>
                          );
                        })}
                      </div>
                    );
                  })}
              </div>
            </div>

            {/* ===== DÉTAIL ===== */}
            {view === "sanscontrat" ? (
              prospectClient ? (
                <div className="detail">
                  <div className="detail-head">
                    <div className="detail-top">
                      <div className="detail-title">
                        <h2>{prospectClient.organisation}</h2>
                        <span className="section-chip">Sans contrat</span>
                      </div>
                    </div>
                    <div className="detail-meta">
                      <span>
                        Dernière activité :{" "}
                        <b>{formatDateFr(prospectClient.derniere_activite)}</b>
                      </span>
                    </div>
                  </div>

                  <div className="props">
                    <div className="prop-card">
                      <div className="prop-head">
                        <Activity size={15} />
                        <span>Activité</span>
                      </div>
                      <div className="prop-row">
                        <span className="k">Interactions</span>
                        <span className="v">{prospectClient.total_interactions}</span>
                      </div>
                      <div className="prop-row">
                        <span className="k">Dernière activité</span>
                        <span className="v">{formatDateFr(prospectClient.derniere_activite)}</span>
                      </div>
                    </div>
                  </div>

                  <div className="detail-foot">
                    <Link
                      to={`/clients/${encodeURIComponent(prospectClient.organisation)}`}
                      className="btn primary"
                    >
                      Voir la fiche client
                    </Link>
                  </div>
                </div>
              ) : (
                <div className="detail">
                  <div className="detail-head">
                    <div className="detail-title">
                      <h2>Prospects</h2>
                      <span className="section-chip">Sans contrat</span>
                    </div>
                    <div className="detail-meta">
                      <span><b>{sansContrat.length}</b> client(s) actif(s) à qualifier</span>
                    </div>
                  </div>
                  <div className="props">
                    <p className="p-4 text-slate-500">Sélectionnez un prospect dans la liste.</p>
                  </div>
                </div>
              )
            ) : selectionContrat ? (
              <div className="detail">
                <div className="detail-head">
                  <div className="detail-top">
                    <div className="detail-title">
                      <h2>{selectionContrat.organisation}</h2>
                      <span className="section-chip">
                        {STATUT_LABEL[selectionContrat.statut] ?? selectionContrat.statut}
                      </span>
                      {selectionContrat.confidentiel && (
                        <span className="section-chip">Confidentiel</span>
                      )}
                    </div>
                    <div className="detail-actions">
                      {!DEMO_MODE && (
                        <>
                      {canRenew(selectionContrat) && (
                        <button
                          type="button"
                          className="btn primary"
                          title="Renouveler l'échéance"
                          onClick={() => {
                            setRenewalMonths(12);
                            setRenewalError(null);
                            setRenewalOpen(true);
                          }}
                        >
                          <RotateCcw size={15} />
                          Renouveler
                        </button>
                      )}

                      <button
                        type="button"
                        className="icon-btn"
                        aria-label="Actions sur le contrat"
                        aria-expanded={menuOpen}
                        onClick={() => setMenuOpen((open) => !open)}
                      >
                        <MoreHorizontal size={18} />
                      </button>

                      {menuOpen && (
                        <div className="detail-dropdown">
                          <ul>
                            <li>
                              <button type="button" onClick={() => openEdit(selectionContrat)}>
                                Modifier
                              </button>
                            </li>
                            <li>
                              {selectionContrat.archive ? (
                                <button type="button" onClick={() => archive(selectionContrat, false)}>
                                  Restaurer
                                </button>
                              ) : (
                                <button type="button" onClick={() => archive(selectionContrat, true)}>
                                  Archiver
                                </button>
                              )}
                            </li>
                          </ul>
                        </div>
                      )}
                        </>
                      )}
                    </div>
                  </div>
                  <div className="detail-meta">
                    <span>
                      Prochaine échéance : <b>{echeanceTexte(selectionContrat)}</b>
                    </span>
                    <span>{TYPE_LABEL[selectionContrat.type] ?? selectionContrat.type}</span>
                  </div>
                </div>

                <div className="props">
                  <div className="prop-card">
                    <div className="prop-head">
                      <CalendarDays size={15} />
                      <span>Échéance</span>
                    </div>
                    <div className="prop-row">
                      <span className="k">Date de fin</span>
                      <span className="v">{formatDateFr(selectionContrat.date_fin)}</span>
                    </div>
                    <div className="prop-row">
                      <span className="k">Période</span>
                      <span className="v">
                        {formatDateFr(selectionContrat.date_debut)} →{" "}
                        {formatDateFr(selectionContrat.date_fin)}
                      </span>
                    </div>
                    <div className="prop-row">
                      <span className="k">Statut</span>
                      <span className="v exp-big">{echeanceTexte(selectionContrat)}</span>
                    </div>
                  </div>

                  <div className="prop-card">
                    <div className="prop-head">
                      <Banknote size={15} />
                      <span>Valeur</span>
                    </div>
                    <div className="prop-row">
                      <span className="k">Valeur estimée</span>
                      <span className="v">{formatCompactFcfa(selectionContrat.valeur_estimee)}</span>
                    </div>
                    <div className="prop-row">
                      <span className="k">Détail</span>
                      <span className="v">{formatFcfa(selectionContrat.valeur_estimee)}</span>
                    </div>
                    <div className="prop-row">
                      <span className="k">Source</span>
                      <span className="v">
                        {selectionContrat.source_valeur === "estimee_forfait" ? "Forfait" : "Volume"}
                      </span>
                    </div>
                  </div>

                  <div className="prop-card">
                    <div className="prop-head">
                      <BarChart3 size={15} />
                      <span>Volume</span>
                    </div>
                    <div className="prop-row">
                      <span className="k">3 ans</span>
                      <span className="v">
                        {selectionContrat.jobs_3ans + selectionContrat.tenders_3ans} publications ·{" "}
                        {selectionContrat.jobs_3ans} offres / {selectionContrat.tenders_3ans} AO
                      </span>
                    </div>
                    <div className="prop-row">
                      <span className="k">12 mois</span>
                      <span className="v">
                        {selectionContrat.jobs_12m} offres · {selectionContrat.tenders_12m} AO
                      </span>
                    </div>
                  </div>

                  <div className="prop-card">
                    <div className="prop-head">
                      <Activity size={15} />
                      <span>Consommation</span>
                    </div>
                    <div className="prop-row">
                      <span className="k">Taux 12 mois</span>
                      <span className="v">
                        {selectionContrat.taux_consommation !== null
                          ? `${selectionContrat.taux_consommation} %`
                          : "—"}
                      </span>
                    </div>
                    <div className="prop-row">
                      <span className="k">Écart</span>
                      <span className="v">
                        {selectionContrat.sous_consommation
                          ? "Sous-consommé"
                          : selectionContrat.sur_consommation
                            ? "Sur-consommé"
                            : "Dans les clous"}
                      </span>
                    </div>
                  </div>
                </div>

                <div className="commercial-card">
                  <div className="commercial-head">
                    <div className="commercial-title">
                      <Briefcase size={15} />
                      <span>Informations contractuelles</span>
                    </div>
                    <span className="section-chip">Contrat</span>
                  </div>
                  <div className="commercial-content">
                    <div className="commercial-item commercial-period">
                      <span className="commercial-label">Période du contrat</span>
                      <strong className="commercial-date">
                        {formatDateFr(selectionContrat.date_debut)} →{" "}
                        {formatDateFr(selectionContrat.date_fin)}
                      </strong>
                    </div>
                    <div className="commercial-item">
                      <span className="commercial-label">Type</span>
                      <strong className="commercial-amount">
                        {TYPE_LABEL[selectionContrat.type] ?? selectionContrat.type}
                      </strong>
                    </div>
                    <div className="commercial-item">
                      <span className="commercial-label">Objet</span>
                      <strong className="commercial-date">{selectionContrat.objet}</strong>
                    </div>
                    {selectionContrat.note && (
                      <div className="commercial-item commercial-period">
                        <span className="commercial-label">Note</span>
                        <strong className="commercial-date">{selectionContrat.note}</strong>
                      </div>
                    )}
                  </div>
                </div>

                <div className="detail-foot">
                  <Link
                    to={`/clients/${encodeURIComponent(selectionContrat.organisation)}`}
                    className="btn primary"
                  >
                    Voir la fiche client
                  </Link>
                </div>
              </div>
            ) : (
              <div className="detail">
                <div className="props">
                  <p className="p-4 text-slate-500">Sélectionnez un contrat dans la liste.</p>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* ===== MODAL (créer / modifier) ===== */}
      {modal && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
          onClick={() => !saving && setModal(null)}
        >
          <div
            className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-2xl bg-white p-6 shadow-lg"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-xl font-bold">
                {modal.mode === "create" ? "Nouveau contrat" : "Modifier le contrat"}
              </h2>
              <button
                type="button"
                className="rounded-lg p-1 hover:bg-slate-100"
                aria-label="Fermer"
                onClick={() => setModal(null)}
              >
                <X size={18} />
              </button>
            </div>

            <div className="space-y-4">
              {modal.mode === "create" && (
                <div>
                  <label className="mb-1 block text-sm font-medium">Nom du contrat</label>
                  <input
                    className={inputCls}
                    value={form.nom_contrat}
                    onChange={(e) => setForm({ ...form, nom_contrat: e.target.value })}
                    placeholder="ex. SAER Emploi 2027"
                  />
                </div>
              )}

              <div>
                <label className="mb-1 block text-sm font-medium">Organisation</label>
                <input
                  className={inputCls}
                  value={form.organisation}
                  onChange={(e) => setForm({ ...form, organisation: e.target.value })}
                  placeholder="ex. SAER EMPLOI"
                />
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="mb-1 block text-sm font-medium">Type</label>
                  <select
                    className={inputCls}
                    value={form.type}
                    onChange={(e) => setForm({ ...form, type: e.target.value })}
                  >
                    <option value="abonnement">Abonnement</option>
                    <option value="a_la_publication">À la publication</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-sm font-medium">Statut</label>
                  <select
                    className={inputCls}
                    value={form.statut}
                    onChange={(e) => setForm({ ...form, statut: e.target.value })}
                  >
                    <option value="actif">En cours</option>
                    <option value="renouvele">Renouvelé</option>
                    <option value="resilie">Résilié</option>
                    <option value="expire">Expiré</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="mb-1 block text-sm font-medium">Début</label>
                  <input
                    type="date"
                    className={inputCls}
                    value={form.date_debut}
                    onChange={(e) => setForm({ ...form, date_debut: e.target.value })}
                  />
                </div>
                <div>
                  <label className="mb-1 block text-sm font-medium">Fin</label>
                  <input
                    type="date"
                    className={inputCls}
                    value={form.date_fin}
                    onChange={(e) => setForm({ ...form, date_fin: e.target.value })}
                  />
                </div>
              </div>

              <div>
                <label className="mb-1 block text-sm font-medium">Objet</label>
                <input
                  className={inputCls}
                  value={form.objet}
                  onChange={(e) => setForm({ ...form, objet: e.target.value })}
                />
              </div>

              <div>
                <label className="mb-1 block text-sm font-medium">Note</label>
                <textarea
                  className={inputCls}
                  rows={3}
                  value={form.note}
                  onChange={(e) => setForm({ ...form, note: e.target.value })}
                />
              </div>

              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={form.confidentiel}
                  onChange={(e) => setForm({ ...form, confidentiel: e.target.checked })}
                />
                Confidentiel (volume masqué, valeur estimée par forfait)
              </label>
            </div>

            {formError && <p className="mt-3 text-sm text-red-600">{formError}</p>}

            <div className="mt-6 flex justify-end gap-3">
              <button
                type="button"
                className="rounded-lg px-4 py-2 text-sm text-slate-600 hover:bg-slate-100"
                disabled={saving}
                onClick={() => setModal(null)}
              >
                Annuler
              </button>
              <button
                type="button"
                className="rounded-lg bg-accent px-4 py-2 text-sm font-medium text-white transition hover:bg-accent-dark disabled:opacity-50"
                disabled={saving || !form.organisation.trim()}
                onClick={save}
              >
                {saving ? "Enregistrement…" : "Enregistrer"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ===== MODAL RENOUVELLEMENT (D3K) ===== */}
      {renewalOpen && selectionContrat && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
          onClick={() => !renewalSaving && setRenewalOpen(false)}
        >
          <div
            className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-2xl bg-white p-6 shadow-lg"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-xl font-bold">
                Renouveler {selectionContrat.nom_contrat}
              </h2>
              <button
                type="button"
                className="rounded-lg p-1 hover:bg-slate-100"
                aria-label="Fermer"
                disabled={renewalSaving}
                onClick={() => setRenewalOpen(false)}
              >
                <X size={18} />
              </button>
            </div>

            <p className="mb-4 text-sm text-slate-500">
              Renouvellement du contrat de {selectionContrat.organisation}.
              Échéance actuelle le {formatDateFr(selectionContrat.date_fin)}.
            </p>

            <dl className="mb-4 space-y-2 rounded-xl border border-slate-200 p-4 text-sm">
              <div className="flex justify-between gap-3">
                <dt className="text-slate-500">Échéance actuelle</dt>
                <dd className="text-right">
                  <span>{formatDateFr(selectionContrat.date_fin)}</span>
                  <span className="ml-2 text-slate-400">
                    {renewalCurrentDays === null
                      ? "date invalide"
                      : renewalCurrentDays < 0
                        ? `expiré depuis ${Math.abs(renewalCurrentDays)} j`
                        : renewalCurrentDays === 0
                          ? "expire aujourd'hui"
                          : `dans ${renewalCurrentDays} j`}
                  </span>
                </dd>
              </div>

              <div className="flex justify-between gap-3 border-t border-slate-100 pt-2">
                <dt className="text-slate-500">Nouvelle échéance</dt>
                <dd className="text-right font-semibold" aria-live="polite">
                  <span>{renewalPreview ? formatDateFr(renewalPreview) : "—"}</span>
                  {renewalNextDays !== null && (
                    <span className="ml-2 text-slate-400">
                      {renewalNextDays < 0
                        ? `expiré depuis ${Math.abs(renewalNextDays)} j`
                        : renewalNextDays === 0
                          ? "expire aujourd'hui"
                          : `dans ${renewalNextDays} j`}
                    </span>
                  )}
                </dd>
              </div>

              <div className="flex justify-between gap-3 border-t border-slate-100 pt-2">
                <dt className="text-slate-500">Base de calcul</dt>
                <dd className="text-right">
                  <span>{renewalBase ? formatDateFr(renewalBase) : "—"}</span>
                  <span className="ml-2 text-slate-400">
                    {renewalExpired
                      ? "date du renouvellement (contrat expiré)"
                      : "échéance actuelle"}
                  </span>
                </dd>
              </div>

              <div className="border-t border-slate-100 pt-2 text-slate-500">
                Durée ajoutée : <b>{formatDuration(renewalMonths)}</b>
              </div>
            </dl>

            <fieldset className="mb-4" disabled={renewalSaving}>
              <legend className="mb-2 text-sm font-medium">Durée du renouvellement</legend>
              <div className="flex flex-wrap gap-2">
                {RENEWAL_DURATIONS.map((preset) => (
                  <button
                    key={preset.months}
                    type="button"
                    className={`rounded-lg border px-3 py-1.5 text-sm ${
                      renewalMonths === preset.months
                        ? "border-accent bg-accent text-white"
                        : "border-slate-300 text-slate-600"
                    }`}
                    aria-pressed={renewalMonths === preset.months}
                    onClick={() => setRenewalMonths(preset.months)}
                  >
                    {preset.label}
                  </button>
                ))}
              </div>
            </fieldset>

            {renewalError && <p className="mb-3 text-sm text-red-600">{renewalError}</p>}

            <div className="flex justify-end gap-3">
              <button
                type="button"
                className="rounded-lg px-4 py-2 text-sm text-slate-600 hover:bg-slate-100"
                disabled={renewalSaving}
                onClick={() => setRenewalOpen(false)}
              >
                Annuler
              </button>
              <button
                type="button"
                className="rounded-lg bg-accent px-4 py-2 text-sm font-medium text-white transition hover:bg-accent-dark disabled:opacity-50"
                disabled={!renewalValid || renewalSaving}
                onClick={() => renew(selectionContrat, renewalMonths)}
              >
                {renewalSaving ? "Enregistrement…" : "Confirmer le renouvellement"}
              </button>
            </div>
          </div>
        </div>
      )}
    </MainLayout>
  );
}
