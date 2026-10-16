import { useParams } from "react-router-dom";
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

interface ClientDetails {
  organisation: string;

  total_jobs: number;

  total_tenders: number;

  total_interactions: number;

  premiere_activite: string;

  derniere_activite: string;

  jours_inactivite: number;

  priorite: string;

  action: string;

  score_reactivation: number;
  insight: string;
}

interface RecentActivity {
  titre: string;
  date_publication_date: string;
  type: string;
}
interface ReactivationClient {
  organisation: string;
  total_jobs: number;
  total_tenders: number;
  total_interactions: number;
  premiere_activite: string;
  derniere_activite: string;
  jours_inactivite: number;
  priorite: string;
  action: string;
  score_reactivation: number;
  insight: string;
}

interface ActivityHistory {
  annee: number;
  jobs: number;
  tenders: number;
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
export default function ClientDetails() {
  const { organisation } = useParams();
  const [client, setClient] = useState<ClientDetails | null>(null);
  const [history, setHistory] = useState<ActivityHistory[]>([]);
  const [activities, setActivities] = useState<RecentActivity[]>([]);
  const [reactivationHistory, setReactivationHistory] = useState([]);
  const [notes, setNotes] = useState<ClientNote[]>([]);
  const [newNote, setNewNote] = useState("");
  const [showActionModal, setShowActionModal] = useState(false);

  const [channel, setChannel] = useState("Téléphone");

  const [result, setResult] = useState("En attente");

  const [comment, setComment] = useState("");

  const loadHistory = () => {
    axios
      .get(
        `http://127.0.0.1:8000/api/client-reactivation-history/${organisation}`,
      )
      .then((res) => setReactivationHistory(res.data));
  };

  useEffect(() => {
    axios
      .get(`http://127.0.0.1:8000/api/client-reactivation/${organisation}`)
      .then((res) => setClient(res.data));

    axios
      .get(`http://127.0.0.1:8000/api/client-history/${organisation}`)
      .then((res) => setHistory(res.data));

    axios
      .get(`http://127.0.0.1:8000/api/client-recent-activity/${organisation}`)
      .then((res) => setActivities(res.data));
    axios
      .get(
        `http://127.0.0.1:8000/api/client-reactivation-history/${organisation}`,
      )
      .then((res) => setReactivationHistory(res.data));
    axios
      .get(`http://127.0.0.1:8000/api/client-notes/${organisation}`)
      .then((res) => setNotes(res.data));
    loadHistory();
  }, [organisation]);

  if (!client) {
    return <MainLayout>Chargement...</MainLayout>;
  }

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
        <span
          className={
            row.type === "Job"
              ? "bg-blue-100 text-blue-700 px-3 py-1 rounded-full"
              : "bg-orange-100 text-orange-700 px-3 py-1 rounded-full"
          }
        >
          {row.type}
        </span>
      ),

      center: true,
    },
  ];

  const historyColumns = [
    {
      name: "Date",
      selector: (row: ReactivationHistory) =>
        new Date(row.action_date).toLocaleString("fr-FR"),
    },
    {
      name: "Canal",
      selector: (row: ReactivationHistory) => row.channel,
    },

    {
      name: "Résultat",

      cell: (row: ReactivationHistory) => (
        <span
          className={
            row.result === "En attente"
              ? "bg-yellow-100 text-yellow-700 px-2 py-1 rounded-full"
              : row.result === "Réponse positive"
                ? "bg-green-100 text-green-700 px-2 py-1 rounded-full"
                : "bg-red-100 text-red-700 px-2 py-1 rounded-full"
          }
        >
          {row.result}
        </span>
      ),
    },

    {
      name: "Commentaire",
      selector: (row: ReactivationHistory) => row.notes,
      wrap: true,
      grow: 2,
    },
  ];
  const addNote = async () => {
    await axios.post("http://127.0.0.1:8000/api/client-notes", {
      organisation,
      auteur: "Sayon",
      note: newNote,
    });

    window.location.reload();
  };

  const addAction = async () => {
    await axios.post("http://127.0.0.1:8000/api/client-reactivation-history", {
      organisation: client.organisation,
      channel: "Téléphone",
      result: "En attente",
      notes: "Action créée depuis SegmentAI",
    });

    window.location.reload();
  };

  const saveAction = async () => {
    await axios.post("http://127.0.0.1:8000/api/client-reactivation-history", {
      organisation: client.organisation,
      channel,
      result,
      notes: comment,
    });

    loadHistory();

    setShowActionModal(false);

    setComment("");
  };
  return (
    <MainLayout>
      <div className="space-y-6">
        <div>
          <h1 className="text-4xl font-bold">{client.organisation}</h1>

          <p className="text-slate-500 mt-2">Fiche client stratégique</p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <div className="bg-white rounded-2xl p-5 shadow-sm">
            <p className="text-sm text-slate-500">Jobs</p>

            <p className="text-3xl font-bold">{client.total_jobs}</p>
          </div>

          <div className="bg-white rounded-2xl p-5 shadow-sm">
            <p className="text-sm text-slate-500">AO</p>

            <p className="text-3xl font-bold">{client.total_tenders}</p>
          </div>

          <div className="bg-white rounded-2xl p-5 shadow-sm">
            <p className="text-sm text-slate-500">Interactions</p>

            <p className="text-3xl font-bold">{client.total_interactions}</p>
          </div>

          <div className="bg-white rounded-2xl p-5 shadow-sm">
            <p className="text-sm text-slate-500">Score</p>

            <p className="text-3xl font-bold text-red-600">
              {client.score_reactivation}
            </p>
          </div>
        </div>

        <div className="bg-white rounded-2xl p-6 shadow-sm">
          <h2 className="text-xl font-semibold mb-4">Informations Clés</h2>

          <div className="grid grid-cols-2 gap-6">
            <div>
              <p className="text-slate-500">Première activité</p>

              <p className="font-medium">{client.premiere_activite}</p>
            </div>

            <div>
              <p className="text-slate-500">Dernière activité</p>

              <p className="font-medium">{client.derniere_activite}</p>
            </div>

            <div>
              <p className="text-slate-500">Jours d'inactivité</p>

              <p className="font-medium">{client.jours_inactivite}</p>
            </div>

            <div>
              <p className="text-slate-500">Priorité</p>

              <p className="font-medium">{client.priorite}</p>
            </div>
          </div>
        </div>

        <div className="bg-white rounded-2xl p-6 shadow-sm">
          <h2 className="text-xl font-semibold mb-6">
            📈 Historique d'activité
          </h2>

          <ResponsiveContainer width="100%" height={350}>
            <BarChart data={history}>
              <XAxis dataKey="annee" />

              <YAxis />

              <Tooltip />

              <Legend />

              <Bar dataKey="jobs" fill="#2563eb" name="Jobs" />

              <Bar dataKey="tenders" fill="#f97316" name="AO" />
            </BarChart>
          </ResponsiveContainer>
        </div>

        <div className="bg-white rounded-2xl p-6 shadow-sm">
          <h2 className="text-xl font-semibold mb-6">📝 Activités Récentes</h2>
          <p className="text-sm text-slate-500 mb-4">
            {activities.length} activités détectées
          </p>
          <DataTable
            columns={activityColumns}
            data={activities}
            pagination
            paginationPerPage={5}
            paginationRowsPerPageOptions={[5, 10, 20]}
            highlightOnHover
            striped
            responsive
          />
        </div>
        <div className="bg-white rounded-2xl p-6 shadow-sm">
          <h2 className="text-xl font-semibold mb-4">
            Opportunité de Réactivation
          </h2>

          <p className="text-sm text-slate-500 mb-4">
            Analyse automatique de l'opportunité commerciale.
          </p>

          <div
            className="
                bg-blue-50
                border-l-4
                border-blue-500
                p-4
                rounded-xl
            "
          >
            <p className="text-slate-700 leading-8">{client.insight}</p>
          </div>
        </div>
        <div className="bg-white rounded-2xl p-6 shadow-sm">
          <h2 className="text-xl font-semibold mb-4">Action Recommandée</h2>

          <motion.div
            whileHover={{
              y: -2,
              scale: 1.03,
            }}
            whileTap={{
              scale: 0.98,
            }}
            className="
              inline-flex
              items-center
              px-5
              py-3
              rounded-full
              bg-red-100
              text-red-700
              font-medium
              shadow-sm
              cursor-pointer
            "
          >
            📞 {client.action}
          </motion.div>
        </div>
        <div className="bg-white rounded-2xl p-6 shadow-sm">
          <h2 className="text-xl font-semibold mb-4">Historique des Actions</h2>

          <div className="bg-white rounded-xl p-4">
            <button
              onClick={() => setShowActionModal(true)}
              className="
                bg-red-600
                text-white
                px-4
                py-2
                rounded-xl
              "
            >
              Marquer comme traité
            </button>

            <DataTable
              columns={historyColumns}
              data={reactivationHistory}
              pagination
              dense
              responsive
            />
          </div>
        </div>
        <div className="bg-white rounded-2xl p-6 shadow-sm">
          <h2 className="text-xl font-semibold mb-4">Notes CRM</h2>

          <div className="bg-white rounded-xl p-4">
            <textarea
              className="
                w-full
                border
                rounded-xl
                p-3
                mb-4
              "
              rows={4}
              value={newNote}
              onChange={(e) => setNewNote(e.target.value)}
            />

            <motion.button
              whileHover={{
                y: -2,
                scale: 1.02,
              }}
              whileTap={{
                scale: 0.97,
              }}
              transition={{
                duration: 0.15,
              }}
              className="
                bg-blue-600
                text-white
                px-5
                py-3
                rounded-full
                shadow-sm
              "
            >
              Ajouter une note
            </motion.button>
          </div>
          <div className="space-y-3 mt-6">
            {notes.length === 0 && (
              <div className="bg-slate-50 rounded-xl p-4">
                Aucune note enregistrée.
              </div>
            )}
            {notes.map((note, index) => (
              <div
                key={index}
                className="
                  bg-slate-50
                  rounded-xl
                  p-4
                "
              >
                <p className="font-medium">{note.auteur}</p>

                <p className="text-sm text-slate-500">
                  {new Date(note.note_date).toLocaleString("fr-FR")}
                </p>

                <p className="mt-2">{note.note}</p>
              </div>
            ))}
          </div>
        </div>
      </div>

      {showActionModal && (
        <div
          className="
      fixed inset-0
      bg-black/50
      flex items-center justify-center
      z-50
    "
        >
          <div
            className="
        bg-white
        rounded-2xl
        p-6
        w-full
        max-w-lg
      "
          >
            <h2 className="text-xl font-bold mb-4">📋 Nouvelle Action</h2>

            <div className="space-y-4">
              <div>
                <label className="block mb-2">Canal</label>

                <select
                  value={channel}
                  onChange={(e) => setChannel(e.target.value)}
                  className="
                w-full
                border
                rounded-xl
                p-3
              "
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
                  className="
                w-full
                border
                rounded-xl
                p-3
              "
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
                  className="
                w-full
                border
                rounded-xl
                p-3
              "
                />
              </div>
            </div>

            <div
              className="
          flex justify-end gap-3 mt-6
        "
            >
              <button
                onClick={() => setShowActionModal(false)}
                className="
              px-4 py-2
              rounded-xl
              bg-gray-100
            "
              >
                Annuler
              </button>

              <button
                onClick={saveAction}
                className="
                  px-4 py-2
                  rounded-xl
                  bg-red-600
                  text-white
                "
              >
                Enregistrer
              </button>
            </div>
          </div>
        </div>
      )}
    </MainLayout>
  );
}
