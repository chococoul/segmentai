import MainLayout from "../layouts/MainLayout";

export default function Settings() {
  return (
    <MainLayout>
      <h1 className="text-4xl font-bold mb-2">
        Paramètres
      </h1>

      <p className="text-slate-500 mb-6">
        Configuration générale de la plateforme.
      </p>

      <div className="grid gap-6">

        <div className="bg-white p-6 rounded-xl shadow-sm">
          <h2 className="text-xl font-semibold mb-4">
            Informations Générales
          </h2>

          <div className="grid gap-4">
            <input
              type="text"
              placeholder="Nom de l'organisation"
              className="border rounded-lg p-3"
            />

            <input
              type="email"
              placeholder="Email administrateur"
              className="border rounded-lg p-3"
            />
          </div>
        </div>

        <div className="bg-white p-6 rounded-xl shadow-sm">
          <h2 className="text-xl font-semibold mb-4">
            Notifications
          </h2>

          <div className="flex items-center justify-between">
            <span>
              Notifications Email
            </span>

            <input type="checkbox" defaultChecked />
          </div>
        </div>

        <div className="bg-white p-6 rounded-xl shadow-sm">
          <h2 className="text-xl font-semibold mb-4">
            Automatisation
          </h2>

          <div className="flex items-center justify-between">
            <span>
              Activer les workflows n8n
            </span>

            <input type="checkbox" />
          </div>
        </div>

        <div className="bg-white p-6 rounded-xl shadow-sm">
          <button className="bg-slate-900 text-white px-6 py-3 rounded-lg hover:bg-slate-700 transition">
            Enregistrer les paramètres
          </button>
        </div>

      </div>
    </MainLayout>
  );
}
