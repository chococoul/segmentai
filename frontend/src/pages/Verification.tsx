import { useEffect, useMemo, useState } from "react";
import axios from "axios";
import {
  Check,
  ExternalLink,
  Loader2,
  Plus,
  RefreshCw,
  X,
} from "lucide-react";
import MainLayout from "../layouts/MainLayout";
import Spinner from "../components/ui/Spinner";
import { apiUrl } from "../lib/api";
import { DEMO_MODE } from "../lib/demo";
import VerificationQueue from "../components/verification/VerificationQueue";

type Origin = "humain" | "robot";
type Review = "propose" | "confirme" | "rejete";

interface VerificationRecord {
  id: number;
  organisation: string;
  checked_on: string;
  source: string;
  result: string;
  evidence_url: string | null;
  confidence: number;
  notes: string | null;
  origin: Origin;
  review: Review;
  published_on: string | null;
  matched_name: string | null;
}

interface ClientScore {
  organisation: string;
}

const SOURCE_LABEL: Record<string, string> = {
  malipage: "Malipages",
  emploi_mali: "Emploi Mali",
  linkedin: "LinkedIn",
  facebook: "Facebook",
  site_web: "Site web",
  appel: "Appel",
  email: "Email",
};

const RESULT_LABEL: Record<string, string> = {
  parti_concurrent: "Parti chez un concurrent",
  publie_ailleurs_site: "Publie sur son site",
  actif_ailleurs: "Actif ailleurs",
  ferme: "Fermé",
  inconnu: "Rien trouvé",
  annonce_trouvee: "Annonce détectée",
};

const RESULT_CLASS: Record<string, string> = {
  parti_concurrent: "bg-rose-100 text-rose-700",
  publie_ailleurs_site: "bg-amber-100 text-amber-700",
  actif_ailleurs: "bg-blue-100 text-blue-700",
  ferme: "bg-slate-200 text-slate-700",
  inconnu: "bg-slate-100 text-slate-600",
  annonce_trouvee: "bg-violet-100 text-violet-700",
};

/** Confiance proposée par défaut selon le résultat observé. */
const DEFAULT_CONFIDENCE: Record<string, number> = {
  parti_concurrent: 80,
  publie_ailleurs_site: 55,
  actif_ailleurs: 50,
  ferme: 100,
  inconnu: 0,
};

const SOURCES = Object.keys(SOURCE_LABEL);
const RESULTS = Object.keys(RESULT_LABEL).filter(
  (result) => result !== "annonce_trouvee",
);

function formatDay(value: string): string {
  const date = new Date(`${value}T00:00:00`);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("fr-FR", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  }).format(date);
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

function today(): string {
  const now = new Date();
  const offset = now.getTimezoneOffset() * 60_000;
  return new Date(now.getTime() - offset).toISOString().slice(0, 10);
}

function Kpi({
  label,
  value,
  hint,
  accent,
}: {
  label: string;
  value: number;
  hint: string;
  accent?: string;
}) {
  return (
    <div className="bg-white rounded-xl p-4 shadow-sm">
      <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
        {label}
      </p>
      <p className={`text-3xl font-bold mt-2 tabular-nums ${accent ?? ""}`}>
        {value}
      </p>
      <p className="text-xs text-slate-500 mt-1">{hint}</p>
    </div>
  );
}

export default function Verification() {
  const [records, setRecords] = useState<VerificationRecord[]>([]);
  const [organisations, setOrganisations] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [detecting, setDetecting] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [form, setForm] = useState({
    organisation: "",
    source: "malipage",
    result: "parti_concurrent",
    confidence: DEFAULT_CONFIDENCE.parti_concurrent,
    checked_on: today(),
    evidence_url: "",
    notes: "",
  });

  const load = () =>
    axios
      .get<VerificationRecord[]>(apiUrl("/api/verification-records?limit=500"))
      .then((res) => {
        setRecords(res.data);
        setError(null);
      })
      .catch(() => setError("Impossible de charger les preuves."))
      .finally(() => setLoading(false));

  useEffect(() => {
    load();

    axios
      .get<ClientScore[]>(apiUrl("/api/client-scores"))
      .then((res) =>
        setOrganisations(
          res.data.map((row) => row.organisation).filter(Boolean).sort(),
        ),
      )
      .catch(() => {});
  }, []);

  const pending = useMemo(
    () => records.filter((record) => record.review === "propose"),
    [records],
  );

  const confirmed = useMemo(
    () => records.filter((record) => record.review === "confirme"),
    [records],
  );

  const totals = useMemo(() => {
    const uniqueOrgs = new Set(
      confirmed.map((record) => record.organisation.toLowerCase()),
    );
    const days = new Set(confirmed.map((record) => record.checked_on));
    return {
      preuves: confirmed.length,
      organisations: uniqueOrgs.size,
      jours: days.size,
      partis: confirmed.filter((record) => record.result === "parti_concurrent")
        .length,
      aQualifier: confirmed.filter((record) => record.result === "inconnu")
        .length,
      aValider: pending.length,
    };
  }, [confirmed, pending]);

  const byDay = useMemo(() => {
    const groups = new Map<string, VerificationRecord[]>();
    for (const record of confirmed) {
      const list = groups.get(record.checked_on) ?? [];
      list.push(record);
      groups.set(record.checked_on, list);
    }
    return Array.from(groups.entries()).sort((a, b) =>
      b[0].localeCompare(a[0]),
    );
  }, [confirmed]);

  const review = async (id: number, decision: "confirme" | "rejete") => {
    setBusyId(id);
    setError(null);
    try {
      await axios.post(apiUrl(`/api/verification-records/${id}/review`), {
        decision,
      });
      await load();
    } catch {
      setError("Décision refusée. La preuve a peut-être déjà été traitée.");
    } finally {
      setBusyId(null);
    }
  };

  const detect = async () => {
    setDetecting(true);
    setError(null);
    setNotice(null);
    try {
      const res = await axios.post(apiUrl("/api/verification-ingest"), {
        limit_companies: 20,
        max_jobs: 60,
        delay: 0.5,
      });
      const { propositions, creees } = res.data as {
        propositions: number;
        creees: number;
      };
      setNotice(
        `${propositions} annonce${propositions > 1 ? "s" : ""} rapprochée${
          propositions > 1 ? "s" : ""
        } du portefeuille, ${creees} nouvelle${creees > 1 ? "s" : ""}.`,
      );
      await load();
    } catch {
      setError(
        "Détection impossible. Vérifie que Malipages répond et que la clé d'écriture est valide.",
      );
    } finally {
      setDetecting(false);
    }
  };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!form.organisation.trim()) {
      setError("Indique l'organisation vérifiée.");
      return;
    }

    setSaving(true);
    setError(null);

    try {
      await axios.post(apiUrl("/api/verification-records"), {
        organisation: form.organisation.trim(),
        source: form.source,
        result: form.result,
        confidence: form.confidence,
        checked_on: form.checked_on,
        evidence_url: form.evidence_url.trim() || null,
        notes: form.notes.trim() || null,
      });

      setForm((previous) => ({
        ...previous,
        organisation: "",
        evidence_url: "",
        notes: "",
      }));
      await load();
    } catch {
      setError("Enregistrement refusé. Vérifie la clé d'écriture et les champs.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <MainLayout>
      <div className="flex flex-wrap items-start justify-between gap-4 mb-6">
        <div>
          <h1 className="mb-2 text-3xl font-bold sm:text-4xl">Preuves de veille</h1>

          <p className="text-slate-500 max-w-3xl">
            Chaque ligne est une vérification datée : où l'organisation publie
            réellement. Les annonces détectées automatiquement sur Malipages
            arrivent en <b>propositions</b> — rien n'entre dans les KPI avant
            validation humaine. L'absence de résultat n'est pas une preuve de
            départ : elle reste <b>à qualifier</b>.
          </p>
        </div>

        {!DEMO_MODE && (
          <button
            type="button"
            onClick={detect}
            disabled={detecting}
            className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium text-white ${
              detecting ? "bg-slate-400" : "bg-slate-900 hover:bg-slate-700"
            }`}
          >
            {detecting ? (
              <Loader2 size={16} className="animate-spin" />
            ) : (
              <RefreshCw size={16} />
            )}
            {detecting ? "Détection en cours…" : "Détecter maintenant"}
          </button>
        )}
      </div>

      {notice && (
        <div className="mb-4 rounded-lg bg-blue-50 border border-blue-200 text-blue-800 text-sm p-3">
          {notice}
        </div>
      )}

      {error && (
        <div className="mb-4 rounded-lg bg-red-50 border border-red-200 text-red-700 text-sm p-3">
          {error}
        </div>
      )}

      <VerificationQueue onSaved={load} />

      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-4 mb-6">
        <Kpi label="Preuves" value={totals.preuves} hint="confirmées" />
        <Kpi
          label="Organisations"
          value={totals.organisations}
          hint="couvertes"
        />
        <Kpi label="Jours" value={totals.jours} hint="avec au moins une preuve" />
        <Kpi
          label="Partis"
          value={totals.partis}
          hint="confirmés chez un concurrent"
          accent="text-rose-600"
        />
        <Kpi
          label="À qualifier"
          value={totals.aQualifier}
          hint="rien trouvé : à re-vérifier"
        />
        <Kpi
          label="À valider"
          value={totals.aValider}
          hint="propositions du robot"
          accent={totals.aValider > 0 ? "text-violet-600" : ""}
        />
      </div>

      {pending.length > 0 && (
        <section className="mb-8">
          <h2 className="text-lg font-semibold mb-3">
            À valider
            <span className="ml-2 rounded-full bg-violet-100 text-violet-700 px-2 py-0.5 text-sm">
              {pending.length}
            </span>
          </h2>

          <p className="text-sm text-slate-500 mb-4">
            Détections automatiques. Confirmer signifie « cette organisation
            publie bien ailleurs » et la fait entrer dans les preuves ;
            rejeter écarte un homonyme ou une annonce qui ne la concerne pas.
          </p>

          <ul className="grid gap-3 lg:grid-cols-2">
            {pending.map((item) => {
              const nameDiffers =
                item.matched_name &&
                item.matched_name.toLowerCase() !==
                  item.organisation.toLowerCase();

              return (
                <li
                  key={item.id}
                  className="bg-white rounded-xl shadow-sm border border-violet-100 p-4"
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-slate-900">
                      {item.organisation}
                    </span>

                    <span className="rounded-full bg-violet-100 text-violet-700 px-2 py-0.5 text-xs font-medium">
                      robot
                    </span>

                    <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600">
                      {SOURCE_LABEL[item.source] ?? item.source}
                    </span>

                    <span className="text-xs text-slate-400 ml-auto">
                      confiance {item.confidence}/100
                    </span>
                  </div>

                  {nameDiffers && (
                    <p className="mt-2 text-sm text-slate-600">
                      Trouvée sous le nom :{" "}
                      <b className="text-slate-800">{item.matched_name}</b>
                    </p>
                  )}

                  <p className="mt-1 text-sm text-slate-600">
                    {item.notes}
                  </p>

                  <div className="mt-3 flex flex-wrap items-center gap-3">
                    <span className="text-xs text-slate-400">
                      publiée le {formatShortDay(item.published_on)}
                    </span>

                    {item.evidence_url && (
                      <a
                        href={item.evidence_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-sm text-blue-600 hover:underline"
                      >
                        Voir l'annonce <ExternalLink size={14} />
                      </a>
                    )}

                    <div className="ml-auto flex gap-2">
                      <button
                        type="button"
                        onClick={() => review(item.id, "rejete")}
                        disabled={busyId === item.id}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-1.5 text-sm text-slate-600 hover:bg-slate-50"
                      >
                        <X size={14} /> Rejeter
                      </button>

                      <button
                        type="button"
                        onClick={() => review(item.id, "confirme")}
                        disabled={busyId === item.id}
                        className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-sm text-white hover:bg-emerald-700"
                      >
                        <Check size={14} /> Confirmer
                      </button>
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        </section>
      )}

      <div className="grid gap-6 xl:grid-cols-[1.7fr_1fr] items-start">
        {/* Preuves par jour */}
        <section className="space-y-4">
          <h2 className="text-lg font-semibold">Preuves par jour</h2>

          {loading && (
            <div className="flex items-center gap-3 text-slate-500">
              <Spinner size="sm" decorative />
              Chargement…
            </div>
          )}

          {!loading && byDay.length === 0 && (
            <div className="bg-white rounded-xl p-6 shadow-sm text-slate-500">
              Aucune preuve confirmée. Lance une détection automatique, valide
              les propositions, ou saisis une vérification à droite.
            </div>
          )}

          {byDay.map(([day, items]) => (
            <div key={day} className="bg-white rounded-xl shadow-sm overflow-hidden">
              <div className="flex items-center justify-between px-5 py-3 bg-slate-50 border-b border-slate-100">
                <h3 className="font-semibold capitalize">{formatDay(day)}</h3>
                <span className="text-sm text-slate-500">
                  {items.length} preuve{items.length > 1 ? "s" : ""}
                </span>
              </div>

              <ul className="divide-y divide-slate-100">
                {items.map((item) => (
                  <li key={item.id} className="px-5 py-4">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-medium text-slate-900">
                        {item.organisation}
                      </span>

                      {item.origin === "robot" && (
                        <span className="rounded-full bg-violet-100 text-violet-700 px-2 py-0.5 text-xs">
                          robot
                        </span>
                      )}

                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600">
                        {SOURCE_LABEL[item.source] ?? item.source}
                      </span>

                      <span
                        className={`rounded-full px-2 py-0.5 text-xs font-medium ${
                          RESULT_CLASS[item.result] ?? "bg-slate-100 text-slate-600"
                        }`}
                      >
                        {RESULT_LABEL[item.result] ?? item.result}
                      </span>

                      <span className="text-xs text-slate-400">
                        confiance {item.confidence}/100
                      </span>

                      {item.evidence_url && (
                        <a
                          href={item.evidence_url}
                          target="_blank"
                          rel="noreferrer"
                          className="ml-auto inline-flex items-center gap-1 text-sm text-blue-600 hover:underline"
                        >
                          Preuve <ExternalLink size={14} />
                        </a>
                      )}
                    </div>

                    {item.notes && (
                      <p className="mt-1 text-sm text-slate-500">{item.notes}</p>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </section>

        {/* Formulaire */}
        <aside className="bg-white rounded-xl shadow-sm p-5 xl:sticky xl:top-6">
          <h2 className="text-lg font-semibold mb-4">Nouvelle preuve</h2>

          <form onSubmit={submit} className="grid gap-3">
            <label className="grid gap-1 text-sm">
              <span className="text-slate-600">Organisation</span>
              <input
                list="organisations"
                value={form.organisation}
                onChange={(event) =>
                  setForm({ ...form, organisation: event.target.value })
                }
                className="border rounded-lg p-2"
                placeholder="Minusma"
              />
              <datalist id="organisations">
                {organisations.map((name) => (
                  <option key={name} value={name} />
                ))}
              </datalist>
            </label>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <label className="grid min-w-0 gap-1 text-sm">
                <span className="text-slate-600">Source consultée</span>
                <select
                  value={form.source}
                  onChange={(event) =>
                    setForm({ ...form, source: event.target.value })
                  }
                  className="w-full min-w-0 rounded-lg border bg-white p-2"
                >
                  {SOURCES.map((source) => (
                    <option key={source} value={source}>
                      {SOURCE_LABEL[source]}
                    </option>
                  ))}
                </select>
              </label>

              <label className="grid min-w-0 gap-1 text-sm">
                <span className="text-slate-600">Résultat</span>
                <select
                  value={form.result}
                  onChange={(event) => {
                    const result = event.target.value;
                    setForm({
                      ...form,
                      result,
                      confidence: DEFAULT_CONFIDENCE[result] ?? 0,
                    });
                  }}
                  className="w-full min-w-0 rounded-lg border bg-white p-2"
                >
                  {RESULTS.map((result) => (
                    <option key={result} value={result}>
                      {RESULT_LABEL[result]}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <label className="grid min-w-0 gap-1 text-sm">
                <span className="text-slate-600">Date</span>
                <input
                  type="date"
                  value={form.checked_on}
                  onChange={(event) =>
                    setForm({ ...form, checked_on: event.target.value })
                  }
                  className="w-full min-w-0 rounded-lg border p-2"
                />
              </label>

              <label className="grid min-w-0 gap-1 text-sm">
                <span className="text-slate-600">Confiance (0-100)</span>
                <input
                  type="number"
                  min={0}
                  max={100}
                  value={form.confidence}
                  onChange={(event) =>
                    setForm({
                      ...form,
                      confidence: Number(event.target.value),
                    })
                  }
                  className="w-full min-w-0 rounded-lg border p-2"
                />
              </label>
            </div>

            <label className="grid gap-1 text-sm">
              <span className="text-slate-600">Lien de la preuve</span>
              <input
                type="url"
                value={form.evidence_url}
                onChange={(event) =>
                  setForm({ ...form, evidence_url: event.target.value })
                }
                className="border rounded-lg p-2"
                placeholder="https://…"
              />
            </label>

            <label className="grid gap-1 text-sm">
              <span className="text-slate-600">Notes</span>
              <textarea
                value={form.notes}
                onChange={(event) => setForm({ ...form, notes: event.target.value })}
                className="border rounded-lg p-2"
                rows={2}
                placeholder="Annonce du 3 novembre, poste de comptable"
              />
            </label>

            <button
              type="submit"
              disabled={saving}
              className={`inline-flex items-center justify-center gap-2 rounded-lg px-4 py-2 text-white ${
                saving ? "bg-slate-400" : "bg-slate-900 hover:bg-slate-700"
              }`}
            >
              <Plus size={16} />
              {saving ? "Enregistrement…" : "Enregistrer la preuve"}
            </button>
          </form>
        </aside>
      </div>
    </MainLayout>
  );
}
