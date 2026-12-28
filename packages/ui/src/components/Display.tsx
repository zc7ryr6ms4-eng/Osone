import { Fragment, type ReactNode, useEffect, useRef, useState } from "react";
import { type Background, PAPER_LANDS, SEASONS, type Shelf, addOwn, readOwn, removeOwn, seasonOf, setBackground, useBackground } from "../background";
import { landOf } from "./Landscape";
import { PICTURES } from "./landscapePictures";

/** Einstellungen › Display (7.0.0): the picture behind everything. A click changes it at once. */
export function DisplaySettings({ day, shelf }: { day?: Date; shelf: Shelf }) {
  const { set, own } = useBackground();
  const file = useRef<HTMLInputElement>(null);
  const [said, setSaid] = useState("");
  const [busy, setBusy] = useState(false);
  // biome-ignore lint: read once, when the page opens
  useEffect(() => void readOwn(shelf, true), []);
  const take = async (f?: File) => {
    if (!f || busy) return;
    setBusy(true);
    setSaid("");
    setSaid(await addOwn(shelf, f));
    setBusy(false);
  };
  const today = day ?? new Date();
  const season = seasonOf(today.getMonth(), false);
  const land = landOf(today.getMonth(), today.getDate(), false);
  const tile = (on: boolean, part: Partial<Background>, src: string, name: string, words?: ReactNode) => (
    <button type="button" className="osone-tile" aria-pressed={on} onClick={() => setBackground(part)}>
      {src ? <img src={src} alt="" draggable={false} /> : <i aria-hidden="true" />}
      <span>{name}{words && <small>{words}</small>}</span>
    </button>
  );
  const name = SEASONS.find(([s]) => s === season)?.[1];
  return (
    <div className="osone-set osone-bg-page">
      <div>
        <section className="osone-set-part">
          <h3>Hintergrund</h3>
          <div className="osone-tiles" data-n="2">
            {tile(set.kind === "papier", { kind: "papier" }, PAPER_LANDS[set.season === "auto" ? season : set.season].src, "Papierlandschaft", "Vier Jahreszeiten")}
            {tile(set.kind === "natur", { kind: "natur" }, PICTURES[land].day.src, "Naturbilder", "Acht Länder, vier Tageszeiten")}
          </div>
        </section>
        <section className="osone-set-part">
          <h3>Eigene Bilder</h3>
          <div className="osone-tiles" data-n="3">
            {own.map((o) => (
              <div key={o.id} className="osone-tile-own">
                {tile(set.kind === "eigen" && set.own === o.id, { kind: "eigen", own: o.id }, o.src, o.name)}
                <button type="button" className="osone-tile-away" aria-label={`${o.name} entfernen`} onClick={() => void removeOwn(shelf, o.id).then((ok) => setSaid(ok ? "" : "Das Bild konnte nicht entfernt werden."))}>Entfernen</button>
              </div>
            ))}
            <button type="button" className="osone-tile osone-tile-add" onClick={() => file.current?.click()}><i aria-hidden="true">+</i><span>{busy ? "Wird geladen …" : "Bild laden"}</span></button>
          </div>
          <input ref={file} type="file" accept="image/jpeg,image/png,image/webp,image/avif" hidden onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; void take(f); }} />
          {said && <p role="alert">{said}</p>}
          <small>JPG, PNG, WebP oder AVIF, am schärfsten ab 2560 × 1440 Pixeln im Querformat. OSone behält eine Kopie; „Entfernen“ löscht nur sie, dein Original bleibt.</small>
        </section>
      </div>
      <div>
        <section className="osone-set-part" data-off={set.kind !== "papier"}>
          <h3>Jahreszeit der Papierlandschaft</h3>
          <div className="osone-set-row">
            <div>Von selbst wechseln<small>Heute: {name}</small></div>
            <button type="button" role="switch" className="osone-toggle" aria-label="Jahreszeit von selbst wechseln" aria-checked={set.season === "auto"} onClick={() => setBackground({ kind: "papier", season: set.season === "auto" ? season : "auto" })} />
          </div>
          <div className="osone-tiles" data-n="2">
            {SEASONS.map(([s, n]) => <Fragment key={s}>{tile(set.kind === "papier" && (set.season === "auto" ? season : set.season) === s, { kind: "papier", season: s }, PAPER_LANDS[s].src, n)}</Fragment>)}
          </div>
        </section>
        <section className="osone-set-part">
          <h3>Licht</h3>
          <div className="osone-set-row">
            <div>Abends und nachts dunkler<small>Papierlandschaft und eigene Bilder folgen der Sonne.</small></div>
            <button type="button" role="switch" className="osone-toggle" aria-label="Abends und nachts dunkler" aria-checked={set.light} onClick={() => setBackground({ light: !set.light })} />
          </div>
        </section>
      </div>
    </div>
  );
}
