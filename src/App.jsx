import { useState } from "react";
import "./App.css";

const API_URL = "https://textinator-backend.onrender.com";
const PASSWORD = "1234";

export default function App() {
  const [text, setText] = useState("");
  const [result, setResult] = useState(null);
  const [files, setFiles] = useState([]);
  const [batchResult, setBatchResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [batchLoading, setBatchLoading] = useState(false);
  const [error, setError] = useState("");

  const analyzeText = async () => {
    if (!text.trim()) return;

    setLoading(true);
    setError("");
    setResult(null);

    try {
      const formData = new FormData();
      formData.append("text", text);

      const response = await fetch(`${API_URL}/analyze`, {
        method: "POST",
        headers: {
          "x-access-password": PASSWORD,
        },
        body: formData,
      });

      if (!response.ok) throw new Error("Analyysi epäonnistui.");

      const data = await response.json();
      setResult(data);
    } catch (err) {
      setError("Backend-yhteys ei onnistunut. Tarkista, että uvicorn on käynnissä.");
    } finally {
      setLoading(false);
    }
  };

  const analyzeBatch = async () => {
    if (!files.length) return;

    setBatchLoading(true);
    setError("");
    setBatchResult(null);

    try {
      const formData = new FormData();

      files.forEach((file) => {
        formData.append("files", file);
      });

      const response = await fetch(`${API_URL}/batch`, {
        method: "POST",
        headers: {
          "x-access-password": PASSWORD,
        },
        body: formData,
      });

      if (!response.ok) throw new Error("Batch-analyysi epäonnistui.");

      const data = await response.json();
      setBatchResult(data);
    } catch (err) {
      setError("Batch-analyysi ei onnistunut. Tarkista backend ja tiedostomuodot.");
    } finally {
      setBatchLoading(false);
    }
  };

  const downloadBatchPdf = async () => {
    if (!files.length) return;

    setError("");

    try {
      const formData = new FormData();

      files.forEach((file) => {
        formData.append("files", file);
      });

      const response = await fetch(`${API_URL}/batch/report/pdf`, {
        method: "POST",
        headers: {
          "x-access-password": PASSWORD,
        },
        body: formData,
      });

      if (!response.ok) throw new Error("PDF-raportti epäonnistui.");

      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);

      const a = document.createElement("a");
      a.href = url;
      a.download = "Textinator_koontiraportti.pdf";
      document.body.appendChild(a);
      a.click();
      a.remove();

      window.URL.revokeObjectURL(url);
    } catch (err) {
      setError("PDF-raportin lataus ei onnistunut.");
    }
  };

  const c = result?.components || {};

  return (
    <div className="page">
      <header className="hero">
        <div className="hero-content">
          <h1>TutkivaOpe</h1>
          <p className="hero-text">
            Tutkimus-, analyysi- ja kehitysalusta opettajille.
          </p>

          <div className="tags">
            <span>Textinator V5.2</span>
            <span>Metodologia</span>
            <span>AI & arviointi</span>
            <span>Open Science</span>
          </div>
        </div>
      </header>

      <main className="container">
        <section className="intro">
          <h2>Textinator Beta</h2>

          <p>
            Textinator analysoi tekstin rakenteellisia piirteitä opettajan
            pedagogisen arvioinnin tueksi.
          </p>

          <p>
            Työkalu ei pyri tunnistamaan “AI-tekstiä”, vaan tarkastelee
            rakenteellista kontrollia, syntaksista puhtautta, luonnollista
            vaihtelua, käsitteellistä pintatasoa ja kappalealoitusten
            kaavamaisuutta.
          </p>
        </section>

        <section className="analyzer">
          <h2>Yksittäinen teksti</h2>

          <textarea
            placeholder="Liitä analysoitava teksti tähän..."
            value={text}
            onChange={(e) => setText(e.target.value)}
          />

          <button onClick={analyzeText} disabled={loading || !text.trim()}>
            {loading ? "Analysoidaan..." : "Analysoi teksti"}
          </button>

          {error && <div className="notice">{error}</div>}

          {result && (
            <div className="results">
              <div className="metric">
                <span>Kokonaisarvio</span>
                <strong>{result.score}/10</strong>
              </div>

              <div className="metric">
                <span>Taso</span>
                <strong>{result.level}</strong>
              </div>

              <div className="metric">
                <span>Tekstityyppi</span>
                <strong>{result.text_type?.label}</strong>
              </div>

              <div className="metric">
                <span>Syntaksinen puhtaus</span>
                <strong>{c.syntax_clean}/10</strong>
              </div>

              <div className="metric">
                <span>Inhimillinen vaihtelu</span>
                <strong>{c.syntax_human}/10</strong>
              </div>

              <div className="metric">
                <span>Syntaksinen AI-tyylisyys</span>
                <strong>{c.syntax_ai}/10</strong>
              </div>

              <div className="metric">
                <span>Rakenteellinen epätasapaino</span>
                <strong>{c.syntax_imbalance_final}/10</strong>
              </div>

              <div className="metric">
                <span>Käsitteellinen pintataso</span>
                <strong>{c.concept_surface}/10</strong>
              </div>

              <div className="metric">
                <span>Kappalealoitusten kaavamaisuus</span>
                <strong>{c.opening_generic}/10</strong>
              </div>

              <div className="metric">
                <span>Sanamäärä</span>
                <strong>{result.word_count}</strong>
              </div>

              <div className="metric">
                <span>Virkkeiden määrä</span>
                <strong>{result.sentence_count}</strong>
              </div>

              <div className="highlights">
                <h3>Tulkinta</h3>
                <p>{result.interpretation}</p>
              </div>

              {result.flags?.length > 0 && (
                <div className="highlights">
                  <h3>Signaalit</h3>
                  <ul>
                    {result.flags.map((flag, index) => (
                      <li key={index}>
                        <strong>{flag.title}:</strong> {flag.text}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {result.teacher_questions?.length > 0 && (
                <div className="highlights">
                  <h3>Opettajan tarkistuskysymykset</h3>
                  <ul>
                    {result.teacher_questions.map((q, index) => (
                      <li key={index}>{q}</li>
                    ))}
                  </ul>
                </div>
              )}

              {result.concepts?.examples?.length > 0 && (
                <div className="highlights">
                  <h3>Käsitteelliset sanat</h3>
                  <p>{result.concepts.examples.join(", ")}</p>
                </div>
              )}

              <div className="notice">
                Textinator ei osoita tekoälyn käyttöä, vilppiä tai tekijyyttä.
                Tulokset kuvaavat tekstin rakenteellisia piirteitä ja voivat
                toimia keskustelun tai jatkokysymysten tukena.
              </div>
            </div>
          )}
        </section>

        <section className="analyzer">
          <h2>Usean tiedoston analyysi</h2>

          <p>
            Valitse useita <strong>.docx</strong> tai tekstitiedostoja. Textinator
            tekee koonnin ja nostaa vahvimmat signaalit näkyviin.
          </p>

          <input
            type="file"
            multiple
            accept=".docx,.txt,.md,.rtf"
            onChange={(e) => setFiles(Array.from(e.target.files))}
          />

          <div className="button-row">
            <button onClick={analyzeBatch} disabled={batchLoading || !files.length}>
              {batchLoading ? "Analysoidaan tiedostoja..." : "Analysoi tiedostot"}
            </button>

            <button onClick={downloadBatchPdf} disabled={!files.length}>
              Lataa PDF-raportti
            </button>
          </div>

          {files.length > 0 && (
            <div className="notice">
              Valittu {files.length} tiedosto(a).
            </div>
          )}

          {batchResult && (
            <div className="results">
              <h3>Koonti</h3>

              <div className="metric">
                <span>Tekstejä</span>
                <strong>{batchResult.summary.count}</strong>
              </div>

              <div className="metric">
                <span>Keskiarvo</span>
                <strong>{batchResult.summary.mean}/10</strong>
              </div>

              <div className="metric">
                <span>Mediaani</span>
                <strong>{batchResult.summary.median}/10</strong>
              </div>

              <div className="metric">
                <span>Tekstejä yli 8.0</span>
                <strong>{batchResult.summary.over_8}</strong>
              </div>

              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Tiedosto</th>
                      <th>Score</th>
                      <th>Taso</th>
                      <th>Pääsignaali</th>
                      <th>Syntax AI</th>
                      <th>Epätasapaino</th>
                    </tr>
                  </thead>
                  <tbody>
                    {batchResult.results
                      .slice()
                      .sort((a, b) => b.score - a.score)
                      .map((r, index) => (
                        <tr key={index}>
                          <td>{r.filename}</td>
                          <td>{r.score}</td>
                          <td>{r.level}</td>
                          <td>{r.main_signal}</td>
                          <td>{r.syntax_ai}</td>
                          <td>{r.syntax_imbalance_final}</td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>

              <div className="notice">
                Taulukko on järjestetty korkeimmasta kokonaisarviosta matalimpaan.
              </div>
            </div>
          )}
        </section>
      </main>
    </div>
  );
}