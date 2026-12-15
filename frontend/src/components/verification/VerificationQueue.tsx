import { useEffect, useState } from "react";
import axios from "axios";
import {
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  HelpCircle,
  Loader2,
  PhoneOff,
  Shuffle,
  TrendingUp,
} from "lucide-react";

import { apiUrl } from "../../lib/api";
import { DEMO_MODE } from "../../lib/demo";

interface QueueVerification {
  date: string;
  source: string;
  resultat: string;
}

interface QueueRow {
  organisation: string;
  jours_silence: number;
  derniere_publication: string | null;
  ca_estime: number;
  tentatives: number;
  derniere_verification: QueueVerification | null;
}

interface QueueResponse {
  total: number;
  total_ca: number;
  suivis: number;
  rows: QueueRow[];
  has_more: boolean;
  seed: number;
}

type Issue = "actif_ailleurs" | "ferme" | "inconnu";

const ISSUES: Record<
  Issue,
  {
    label: string;
    hint: string;
    confidence: number;
    className: string;
    icon: typeof CheckCircle2;
  }
> = {
  actif_ailleurs: {
    label: "Active",
    hint: "publié ailleurs, répondu, ou activité visible",
    confidence: 50,
    className: "border-emerald-200 bg-emerald-50 text-emerald-700",
    icon: CheckCircle2,
  },
  ferme: {
    label: "Fermée",
    hint: "liquidation, numéro mort, contact confirmé",
    confidence: 100,
    className: "border-slate-300 bg-slate-100 text-slate-700",
    icon: PhoneOff,
  },
  inconnu: {
    label: "Rien trouvé",
    hint: "on garde le compte dans la file",
    confidence: 0,
    className: "border-amber-200 bg-amber-50 text-amber-700",
    icon: HelpCircle,
  },
};

const SOURCE_OPTIONS = [
  { value: "appel", label: "Appel" },
  { value: "email", label: "Email" },
  { value: "site_web", label: "Site web" },
  { value: "linkedin", label: "LinkedIn" },
  { value: "facebook", label: "Facebook" },
  { value: "malipage", label: "Malipages" },
  { value: "emploi_mali", label: "Emploi Mali" },
];

const RESULT_LABEL: Record<string, string> = {
  actif_ailleurs: "Actif ailleurs",
  parti_concurrent: "Parti chez un concurrent",
  publie_ailleurs_site: "Publie sur son site",
  ferme: "Fermé",
  inconnu: "Rien trouvé",
};

function formatFcfa(value: number): string {
  return new Intl.NumberFormat("fr-FR", {
    style: "currency",
    currency: "XOF",
    maximumFractionDigits: 0,
  }).format(value);
}

function formatShortDay(value: string | null): string {
  if (!value) return "date inconnue";
  const date = new Date(`${value}T00:00:00`);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("fr-FR", {
    day: "numeric",
    month: "short",
    year: "numeric",
  }).format(date);
}

/**
 * File des comptes que « 12 mois de silence » rend candidats à une vérification.
 *
 * La file ne conclut rien : elle propose un travail de vérification. Chaque
 * enregistrement passe par `organisation_verification`, donc un compte revient
 * dans les relances dès qu'une preuve d'activité est saisie.
 */
export default function VerificationQueue({
  onSaved,
}: {
  onSaved?: () => void;
}) {
  const [queue, setQueue] = useState<QueueResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [mode, setMode] = useState<"ca" | "sample">("ca");
  const [openOrg, setOpenOrg] = useState<string | null>(null);
  const [issue, setIssue] = useState<Issue>("actif_ailleurs");
  const [source, setSource] = useState("appel");
  const [reference, setReference] = useState("");
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    fetchQueue();
  };

  const fetchQueue = () => {
    const query =
      mode === "sample"
        ? "/api/verification-queue?sample=30&limit=30"
        : "/api/verification-queue?limit=50";

    return axios
      .get<QueueResponse>(apiUrl(query))
      .then((res) => {
        setQueue(res.data);
        setError(null);
      })
      .catch(() => setError("Impossible de charger la file de vérification."))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    let active = true;

    const query =
      mode === "sample"
        ? "/api/verification-queue?sample=30&limit=30"
        : "/api/verification-queue?limit=50";

    axios
      .get<QueueResponse>(apiUrl(query))
      .then((res) => {
        if (active) {
          setQueue(res.data);
          setError(null);
        }
      })
      .catch(() => {
        if (active) setError("Impossible de charger la file de vérification.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [mode]);

  const open = (row: QueueRow) => {
    if (openOrg === row.organisation) {
      setOpenOrg(null);
      return;
    }
    setOpenOrg(row.organisation);
    setIssue("actif_ailleurs");
    setSource("appel");
    setReference("");
    setNotes("");
    setNotice(null);
  };

  // « Rien trouvé » est une information en soi : il ne demande pas de preuve.
  // Les deux autres issues changent un statut, donc il faut une référence.
  const referenceRequired = issue !== "inconnu";

  const save = async (row: QueueRow) => {
    if (referenceRequired && !reference.trim()) {
      setError("Indique la preuve : URL, date d'appel ou nom de l'interlocuteur.");
      return;
    }

    setSaving(true);
    setError(null);
    setNotice(null);

    try {
      await axios.post(apiUrl("/api/verification-records"), {
        organisation: row.organisation,
        source,
        result: issue,
        confidence: ISSUES[issue].confidence,
        evidence_url: reference.trim().startsWith("http")
          ? reference.trim()
          : null,
        notes: [reference.trim(), notes.trim()].filter(Boolean).join(" · "),
      });

      setNotice(
        `${row.organisation} : ${ISSUES[issue].label.toLowerCase()} enregistré.`,
      );
      setOpenOrg(null);
      await load();
      onSaved?.();
    } catch {
      setError("Enregistrement refusé. Vérifie la clé d'écriture et les champs.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="mb-8 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">
            File à vérifier
            {queue && (
              <span className="ml-2 rounded-full bg-slate-100 px-2 py-0.5 text-sm font-medium text-slate-600">
                {queue.total}
              </span>
            )}
          </h2>

          <p className="mt-1 max-w-2xl text-sm text-slate-500">
            Comptes sans publication depuis 12 mois et sans activité trouvée
            ailleurs. Ce sont des <b>candidats à vérifier</b>, pas des
            fermetures : chaque vérification les fait sortir de la file ou
            confirme la fermeture.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => {
              setLoading(true);
              setMode("ca");
            }}
            className={`inline-flex items-center gap-2 rounded-lg border px-3 py-1.5 text-sm ${
              mode === "ca"
                ? "border-slate-900 bg-slate-900 text-white"
                : "border-slate-200 text-slate-600 hover:bg-slate-50"
            }`}
          >
            <TrendingUp size={14} /> Plus gros CA
          </button>

          <button
            type="button"
            onClick={() => {
              setLoading(true);
              setMode("sample");
            }}
            className={`inline-flex items-center gap-2 rounded-lg border px-3 py-1.5 text-sm ${
              mode === "sample"
                ? "border-slate-900 bg-slate-900 text-white"
                : "border-slate-200 text-slate-600 hover:bg-slate-50"
            }`}
          >
            <Shuffle size={14} /> Échantillon (30)
          </button>
        </div>
      </div>

      {queue && (
        <p className="mt-3 text-xs text-slate-500">
          {mode === "ca"
            ? `${queue.total} comptes · ${formatFcfa(queue.total_ca)} de CA historique · ${queue.suivis} déjà vérifiés`
            : `Tirage reproductible (graine ${queue.seed ?? 20261112}) sur ${queue.total} comptes : sert à mesurer l'erreur de la règle, pas à choisir les meilleurs clients.`}
        </p>
      )}

      {notice && (
        <div className="mt-3 rounded-lg border border-emerald-200 bg-emerald-50 p-2 text-sm text-emerald-800">
          {notice}
        </div>
      )}

      {error && (
        <div className="mt-3 rounded-lg border border-red-200 bg-red-50 p-2 text-sm text-red-700">
          {error}
        </div>
      )}

      {loading && (
        <p className="mt-4 inline-flex items-center gap-2 text-sm text-slate-500">
          <Loader2 size={16} className="animate-spin" /> Chargement de la file…
        </p>
      )}

      {!loading && queue?.rows.length === 0 && (
        <p className="mt-4 text-sm text-slate-500">
          Aucun compte à vérifier dans cette vue.
        </p>
      )}

      <ul className="mt-4 divide-y divide-slate-100">
        {queue?.rows.map((row) => {
          const expanded = openOrg === row.organisation;

          return (
            <li key={row.organisation} className="py-3">
              <button
                type="button"
                onClick={() => open(row)}
                className="flex w-full flex-wrap items-center gap-x-4 gap-y-1 text-left"
              >
                <span className="font-medium text-slate-900">
                  {row.organisation}
                </span>

                <span className="text-sm text-slate-500">
                  {row.jours_silence} j de silence · dernière publication{" "}
                  {formatShortDay(row.derniere_publication)}
                </span>

                <span className="text-sm font-medium tabular-nums text-slate-700">
                  {formatFcfa(row.ca_estime)}
                </span>

                {row.tentatives > 0 && (
                  <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs text-amber-800">
                    {row.tentatives} tentative{row.tentatives > 1 ? "s" : ""} ·{" "}
                    {RESULT_LABEL[row.derniere_verification?.resultat ?? ""] ??
                      "à revoir"}
                  </span>
                )}

                <span className="ml-auto text-slate-400">
                  {expanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
                </span>
              </button>

              {expanded && (
                <div className="mt-3 rounded-xl border border-slate-200 bg-slate-50 p-3">
                  {DEMO_MODE ? (
                    <p className="text-sm text-slate-500">
                      Saisie désactivée : cette instance publique est en lecture
                      seule. La file reste consultable, les preuves ne peuvent
                      pas être enregistrées.
                    </p>
                  ) : (
                  <>
                  <div className="grid gap-2 sm:grid-cols-3">
                    {(Object.keys(ISSUES) as Issue[]).map((key) => {
                      const option = ISSUES[key];
                      const Icon = option.icon;
                      const active = issue === key;

                      return (
                        <button
                          key={key}
                          type="button"
                          onClick={() => setIssue(key)}
                          className={`flex items-start gap-2 rounded-lg border p-2 text-left text-sm ${
                            active
                              ? option.className
                              : "border-slate-200 bg-white text-slate-600 hover:bg-slate-100"
                          }`}
                        >
                          <Icon size={16} className="mt-0.5 shrink-0" />
                          <span>
                            <span className="font-medium">{option.label}</span>
                            <span className="block text-xs opacity-80">
                              {option.hint}
                            </span>
                          </span>
                        </button>
                      );
                    })}
                  </div>

                  <div className="mt-3 grid gap-2 sm:grid-cols-2">
                    <label className="grid gap-1 text-sm">
                      <span className="text-slate-600">Source</span>
                      <select
                        value={source}
                        onChange={(event) => setSource(event.target.value)}
                        className="rounded-lg border bg-white p-2"
                      >
                        {SOURCE_OPTIONS.map((option) => (
                          <option key={option.value} value={option.value}>
                            {option.label}
                          </option>
                        ))}
                      </select>
                    </label>

                    <label className="grid gap-1 text-sm">
                      <span className="text-slate-600">
                        Preuve {referenceRequired ? "(obligatoire)" : "(facultative)"}
                      </span>
                      <input
                        value={reference}
                        onChange={(event) => setReference(event.target.value)}
                        className="rounded-lg border p-2"
                        placeholder="URL, date d'appel, interlocuteur"
                      />
                    </label>
                  </div>

                  <label className="mt-2 grid gap-1 text-sm">
                    <span className="text-slate-600">Note</span>
                    <textarea
                      value={notes}
                      onChange={(event) => setNotes(event.target.value)}
                      rows={2}
                      className="rounded-lg border p-2"
                      placeholder="Ce qui a été vu ou dit, sans interprétation"
                    />
                  </label>

                  <div className="mt-3 flex items-center justify-between gap-2">
                    <span className="text-xs text-slate-500">
                      {row.derniere_verification
                        ? `Dernière tentative : ${formatShortDay(
                            row.derniere_verification.date,
                          )} · ${
                            RESULT_LABEL[row.derniere_verification.resultat] ??
                            row.derniere_verification.resultat
                          }`
                        : "Jamais vérifié"}
                    </span>

                    <button
                      type="button"
                      onClick={() => save(row)}
                      disabled={saving}
                      className={`inline-flex items-center gap-2 rounded-lg px-3 py-1.5 text-sm font-medium text-white ${
                        saving ? "bg-slate-400" : "bg-slate-900 hover:bg-slate-700"
                      }`}
                    >
                      {saving && <Loader2 size={14} className="animate-spin" />}
                      Enregistrer
                    </button>
                  </div>
                  </>
                  )}
                </div>
              )}
            </li>
          );
        })}
      </ul>

      {queue?.has_more && mode === "ca" && (
        <p className="mt-3 text-xs text-slate-500">
          Les 50 plus gros CA sont affichés ; le reste de la file suit après
          vérification.
        </p>
      )}
    </section>
  );
}
