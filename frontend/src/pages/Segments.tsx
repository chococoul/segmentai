import { useState } from "react";
import MainLayout from "../layouts/MainLayout";
import { Search } from "lucide-react";

const publications = [
  {
    date: "15/09/2025",
    organisation: "World Vision",
    type: "Offre d'emploi",
    secteur: "ONG",
    ville: "Bamako",
  },
  {
    date: "18/11/2025",
    organisation: "FHI360",
    type: "Offre d'emploi",
    secteur: "Industrie",
    ville: "Mopti",
  },
  {
    date: "24/08/2025",
    organisation: "Save the Children",
    type: "Appel d'offres",
    secteur: "Institution",
    ville: "Sikasso",
  },
];

export default function Segments() {
   const [search, setSearch] = useState("");
   
  return (
    <MainLayout>
      <h1 className="text-4xl font-bold mb-2">
        Publications
      </h1>

      <p className="text-slate-500 mb-6">
        Suivi des offres d'emploi et appels d'offres publiés.
      </p>

      <div className="bg-white p-4 rounded-xl shadow-sm mb-6 flex items-center gap-3">
        <Search size={18} />
        <input
          type="text"
          placeholder="Rechercher une organisation..."
          className="w-full outline-none"
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>

      <div className="mb-4">
        <span className="text-sm text-slate-500">
          {publications.length} publications affichées
        </span>
      </div>

      <div className="bg-white rounded-xl shadow-sm overflow-hidden">
        <table className="w-full">
          <thead className="bg-slate-100">
            <tr>
              <th className="p-4 text-left">Date</th>
              <th className="p-4 text-left">Organisation</th>
              <th className="p-4 text-left">Type</th>
              <th className="p-4 text-left">Secteur</th>
              <th className="p-4 text-left">Ville</th>
              <th className="p-4 text-left">Action</th>
            </tr>
          </thead>

          <tbody>
            {publications.map((pub, index) => (
              <tr key={index} className="border-t">
                <td className="p-4">{pub.date}</td>

                <td className="p-4 font-medium">
                  {pub.organisation}
                </td>

                <td className="p-4">
                  <span
                    className={`px-3 py-1 rounded-full text-sm ${
                      pub.type === "Appel d'offres"
                        ? "bg-orange-100 text-orange-700"
                        : "bg-blue-100 text-blue-700"
                    }`}
                  >
                    {pub.type}
                  </span>
                </td>

                <td className="p-4">{pub.secteur}</td>

                <td className="p-4">{pub.ville}</td>

                <td className="p-4">
                  <button className="bg-slate-900 hover:bg-slate-700 text-white px-3 py-1 rounded-lg transition">
                    Voir
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </MainLayout>
  );
}