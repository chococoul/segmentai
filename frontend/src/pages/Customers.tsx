import MainLayout from "../layouts/MainLayout";
import { Search } from "lucide-react";
import { useEffect, useState } from "react";
import axios from "axios";

 interface Organisation {
  nom_entreprise: string;
  publications: number;
}

export default function Customers() {
   

    const [organisations, setOrganisations] = useState<Organisation[]>([]);
    const [search, setSearch] = useState("");
    
        
    
useEffect(() => {
        axios.get(
            "http://127.0.0.1:8000/api/organisations"
            )
            .then((response) => {
            setOrganisations(response.data);
            })
            .catch((error) => {
            console.error(error);
            });
}, []);
    
    const getSegment = (publications: number) => {
  if (publications >= 50) return "Premium";
  if (publications >= 20) return "Active";
  return "Occasionnelle";
};

const getStatus = (publications: number) => {
  if (publications >= 20) return "Active";
  return "Inactive";
    };
    const filteredOrganisations = organisations.filter((org) =>
  org.nom_entreprise
    .toLowerCase()
    .includes(search.toLowerCase())
);
  return (
    <MainLayout>
      <h1 className="text-4xl font-bold mb-2">
        Organisations
      </h1>

      <p className="text-slate-500 mb-6">
        Gestion et analyse des organisations publiant sur Malibaara.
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
          {filteredOrganisations.length} publications affichées
        </span>
      </div>
      <div className="bg-white rounded-xl shadow-sm overflow-hidden">
        <table className="w-full">
          <thead className="bg-slate-100">
            <tr>
              <th className="p-4 text-left">Organisation</th>
              <th className="p-4 text-left">Publications</th>
              <th className="p-4 text-left">Segment</th>
                <th className="p-4 text-left">Statut</th>
                <th className="p-4 text-left"></th>
            </tr>
          </thead>

          <tbody>
            {filteredOrganisations.map((org) => (
              <tr
                key={org.nom_entreprise}
                className="border-t"
              >
                <td className="p-4">{org.nom_entreprise}</td>

                <td className="p-4">
                  {org.publications}
                </td>

                <td className="p-4">
                    <span
                        className={`px-3 py-1 rounded-full text-sm ${
                        getSegment(org.publications) === "Premium"
                            ? "bg-yellow-100 text-yellow-700"
                            : getSegment(org.publications) === "Active"
                            ? "bg-blue-100 text-blue-700"
                            : "bg-orange-100 text-orange-700"
                        }`}
                    >
                        {getSegment(org.publications)}
                    </span>
                </td>

                <td className="p-4">
                    <span
                        className={`px-3 py-1 rounded-full text-sm ${
                        getStatus(org.publications) === "Active"
                            ? "bg-green-100 text-green-700"
                            : "bg-red-100 text-red-700"
                        }`}
                    >
                        {getStatus(org.publications)}
                    </span>
                </td>
                <td className="p-4">
                <button
                    className="bg-slate-900 hover:bg-slate-700 text-white px-3 py-1 rounded-lg transition"
                    >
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