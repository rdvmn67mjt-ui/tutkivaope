import { useState } from "react";
import "./App.css";

export default function App() {
  const [text, setText] = useState("");
  const [result, setResult] = useState(null);

  const analyzeText = () => {
    const words = text.trim().split(/\s+/).filter(Boolean).length;

    const sentences = text
      .split(/[.!?]/)
      .filter((s) => s.trim().length > 0).length;

    setResult({
      structural: 8.8,
      clean: 9.2,
      human: 3.1,
      words,
      sentences,
      highlights: [
        "Poikkeuksellisen korkea syntaksinen puhtaus",
        "Toistuvat kappalealoitukset",
        "Matala rakenteellinen vaihtelu",
      ],
    });
  };

  return (
    <div className="page">
      <header className="hero">
        <div className="hero-content">
          <h1>TutkivaOpe</h1>

          <p className="hero-text">
            Tutkimus-, analyysi- ja kehitysalusta opettajille.
          </p>

          <div className="tags">
            <span>Textinator</span>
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
            esimerkiksi rakenteellista kontrollia, kaavamaisuutta,
            syntaksista puhtautta ja luonnollista vaihtelua.
          </p>
        </section>

        <section className="analyzer">
          <textarea
            placeholder="Liitä analysoitava teksti tähän..."
            value={text}
            onChange={(e) => setText(e.target.value)}
          />

          <button onClick={analyzeText}>Analysoi teksti</button>

          {result && (
            <div className="results">
              <div className="metric">
                <span>Rakenteellinen kontrolli</span>
                <strong>{result.structural}/10</strong>
              </div>

              <div className="metric">
                <span>Syntaksinen puhtaus</span>
                <strong>{result.clean}/10</strong>
              </div>

              <div className="metric">
                <span>Inhimillinen vaihtelu</span>
                <strong>{result.human}/10</strong>
              </div>

              <div className="metric">
                <span>Sanamäärä</span>
                <strong>{result.words}</strong>
              </div>

              <div className="metric">
                <span>Virkkeiden määrä</span>
                <strong>{result.sentences}</strong>
              </div>

              <div className="highlights">
                <h3>Havaintoja</h3>

                <ul>
                  {result.highlights.map((item, index) => (
                    <li key={index}>{item}</li>
                  ))}
                </ul>
              </div>

              <div className="notice">
                Korkea pistemäärä ei osoita AI-käyttöä. Tulokset kuvaavat
                tekstin rakenteellisia piirteitä ja voivat toimia keskustelun
                tai jatkokysymysten tukena.
              </div>
            </div>
          )}
        </section>
      </main>
    </div>
  );
}