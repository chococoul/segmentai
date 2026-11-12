import MainLayout from "../layouts/MainLayout";
import { Search } from "lucide-react";
import { useEffect, useState } from "react";
import axios from "axios";
import { Link } from "react-router-dom";
import { apiUrl } from "../lib/api";
import { formatPublicationType } from "../components/risk/formatters";

interface Publication {
  nom_entreprise: string;
  date_publication: string;
  type_publication: string;
  secteur: string;
  ville: string;
}
export default function Publications() {

    const [publications, setPublications] = useState<Publication[]>([]);
    const [search, setSearch] = useState("");
    const [typeFilter, setTypeFilter] = useState("Tous");

    useEffect(() => {
        axios
        .get(apiUrl("/api/publications"))
        .then((response) => {
          setPublications(response.data);
        })
        .catch(console.error);
    }, []);

    const searchTerm = search.trim().toLowerCase();

const filteredPublications = publications.filter((pub) => {
  const searchMatch =
    pub.nom_entreprise.toLowerCase().includes(searchTerm) ||
    pub.secteur.toLowerCase().includes(searchTerm) ||
    pub.ville.toLowerCase().includes(searchTerm) ||
    pub.type_publication.toLowerCase().includes(searchTerm);

  const typeMatch =
    typeFilter === "Tous" ||
    pub.type_publication === typeFilter;

  return searchMatch && typeMatch;
});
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
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Rechercher une publication..."
            className="w-full outline-none"
        />

          </div>
          
          <div className="flex gap-3 mb-6">
  <select
    value={typeFilter}
    onChange={(e) => setTypeFilter(e.target.value)}
    className="bg-white p-3 rounded-xl shadow-sm"
  >
    <option value="Tous">Tous</option>
    <option value="offre_emploi">
      Offres d'emploi
    </option>
    <option value="appel_offre">
      Appels d'offres
    </option>
  </select>
</div>

      <div className="mb-4">
        <span className="text-sm text-slate-500">
          {filteredPublications.length} publications affichées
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
            {filteredPublications.map((pub, index) => (
              <tr key={index} className="border-t">
                <td className="p-4">{pub.date_publication}</td>

                <td className="p-4 font-medium">
                  {pub.nom_entreprise}
                </td>

                <td className="p-4">
                  <span
                    className={`px-3 py-1 rounded-full text-sm ${
                      pub.type_publication === "appel_offre"
                        ? "bg-orange-100 text-orange-700"
                        : "bg-blue-100 text-blue-700"
                    }`}
                  >
                    {formatPublicationType(pub.type_publication)}
                  </span>
                </td>

                <td className="p-4">{pub.secteur}</td>

                <td className="p-4">{pub.ville}</td>

                <td className="p-4">
                  <Link
                    to={`/clients/${encodeURIComponent(pub.nom_entreprise)}`}
                    className="bg-slate-900 hover:bg-slate-700 text-white px-3 py-1 rounded-lg transition"
                  >
                    Voir
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </MainLayout>
  );
}