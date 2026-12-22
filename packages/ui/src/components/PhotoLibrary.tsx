import { PageHead } from "./PageHead";
import { type FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { LocalApi } from "./LocalApps";

interface Photo { path: string; name: string; album: string; modified: string; size: number }
interface Listing { ok: boolean; folder: string; items: Photo[]; truncated?: boolean; message: string }

/** Loads a picture from /osone/local/<path> and returns an address the page can show; null on failure. */
export type LocalBlob = (path: string) => Promise<string | null>;

const dateFmt = new Intl.DateTimeFormat("de-DE", { day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit" });
const megabytes = (bytes: number) => `${(bytes / 1_048_576).toFixed(1).replace(".", ",")} MB`;
const query = (p: Photo) => encodeURIComponent(p.path);

/** Sample library for the layout pictures; no files are read then. */
const SAMPLE: Listing = {
  ok: true,
  folder: "/run/media/tuxlux/Volume/bilder 2026",
  message: "",
  items: Array.from({ length: 18 }, (_, i) => ({
    path: `beispiel-${i + 1}.jpg`,
    name: `IMG_${2401 + i}.jpg`,
    album: i < 9 ? "Urlaub" : "Familie",
    modified: new Date(Date.UTC(2026, 10, 28 - i, 14, 5)).toISOString(),
    size: 6_400_000 + i * 180_000,
  })),
};

function Thumb({ photo, load, preview, index }: { photo: Photo; load: LocalBlob; preview: boolean; index: number }) {
  const box = useRef<HTMLDivElement | null>(null);
  const [src, setSrc] = useState<string | null>(null);

  useEffect(() => {
    if (preview || !box.current) return;
    let alive = true;
    let made: string | null = null;
    const watcher = new IntersectionObserver(
      (entries) => {
        if (!entries.some((e) => e.isIntersecting)) return;
        watcher.disconnect();
        void load(`photos/thumb?path=${query(photo)}`).then((url) => {
          made = url;
          if (alive) setSrc(url);
          else if (url) URL.revokeObjectURL(url);
        });
      },
      { rootMargin: "300px" },
    );
    watcher.observe(box.current);
    return () => {
      alive = false;
      watcher.disconnect();
      if (made) URL.revokeObjectURL(made);
    };
  }, [photo, load, preview]);

  return (
    <div ref={box} className="osone-photo-thumb" style={preview ? { background: `hsl(${(index * 37) % 360} 28% ${30 + (index % 4) * 6}%)` } : undefined}>
      {src && <img src={src} alt={photo.name} draggable={false} />}
    </div>
  );
}

/**
 * Cloud tab: the pictures of one folder as a library, in the manner of a photo workflow program:
 * a grid of thumbnails, a large single view with a film strip, arrow keys to move.
 * Pictures are only read; nothing is changed, moved or uploaded.
 */
export function PhotoLibrary({ api, load, onBack, preview = false }: { api: LocalApi; load: LocalBlob; onBack: () => void; preview?: boolean }) {
  const [listing, setListing] = useState<Listing | null>(preview ? SAMPLE : null);
  const [failed, setFailed] = useState(false);
  const [selected, setSelected] = useState(0);
  const [loupe, setLoupe] = useState(false);
  const [size, setSize] = useState(170);
  const [album, setAlbum] = useState("");
  const [folderDraft, setFolderDraft] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [big, setBig] = useState<string | null>(null);
  const strip = useRef<HTMLDivElement | null>(null);

  const refresh = useCallback(async () => {
    if (preview) return;
    const r = (await api("GET", "photos")) as Listing | null;
    setFailed(r === null);
    if (r) setListing(r);
  }, [api, preview]);

  useEffect(() => void refresh(), [refresh]);

  const albums = useMemo(() => Array.from(new Set((listing?.items ?? []).map((p) => p.album))).sort(), [listing]);
  const photos = useMemo(() => (listing?.items ?? []).filter((p) => !album || p.album === album), [listing, album]);
  const current = photos[Math.min(selected, photos.length - 1)];

  useEffect(() => setSelected(0), [album, listing?.folder]);

  // The large picture of the single view.
  useEffect(() => {
    if (!loupe || !current || preview) return setBig(null);
    let alive = true;
    let made: string | null = null;
    setBig(null);
    void load(`photos/file?path=${query(current)}`).then((url) => {
      made = url;
      if (alive) setBig(url);
      else if (url) URL.revokeObjectURL(url);
    });
    return () => {
      alive = false;
      if (made) URL.revokeObjectURL(made);
    };
  }, [loupe, current, load, preview]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement | null)?.tagName === "INPUT") return;
      if (e.key === "ArrowRight") setSelected((i) => Math.min(i + 1, photos.length - 1));
      else if (e.key === "ArrowLeft") setSelected((i) => Math.max(i - 1, 0));
      else if (e.key === "Enter" || e.key.toLowerCase() === "e") setLoupe(true);
      else if (e.key === "Escape" || e.key.toLowerCase() === "g") setLoupe(false);
      else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [photos.length]);

  useEffect(() => {
    strip.current?.querySelector(".selected")?.scrollIntoView({ block: "nearest", inline: "center" });
  }, [selected, loupe]);

  const changeFolder = (e: FormEvent) => {
    e.preventDefault();
    if (!folderDraft?.trim() || preview) return setFolderDraft(null);
    void api("PUT", "photos/folder", { folder: folderDraft.trim() }).then((r) => {
      if (!r) return setNote("Diesen Ordner gibt es nicht oder OSone antwortet nicht.");
      setListing(r as unknown as Listing);
      setFolderDraft(null);
      setNote("");
    });
  };

  return (
    <div className="osone-sheet osone-photos">
      <PageHead title="Deine Photos" sub={`${photos.length === 1 ? "1 Bild" : `${photos.length} Bilder`}, neueste zuerst.`}>
        <button type="button" className="osone-pill" onClick={onBack}>
          Zurück zum Gespräch
        </button>
      </PageHead>
      <header className="osone-photos-bar">
        <div className="osone-photos-title">
          {folderDraft === null ? (
            <button type="button" className="osone-photos-folder" title="Ordner ändern" onClick={() => setFolderDraft(listing?.folder ?? "")}>
              {listing?.folder ?? "…"}
            </button>
          ) : (
            <form onSubmit={changeFolder}>
              <input autoFocus aria-label="Ordner" value={folderDraft} onChange={(e) => setFolderDraft(e.target.value)} spellCheck={false} />
              <button type="submit">Übernehmen</button>
              <button type="button" onClick={() => setFolderDraft(null)}>
                Abbrechen
              </button>
            </form>
          )}
        </div>
        <div className="osone-photos-tools">
          {albums.length > 1 && (
            <select aria-label="Unterordner" value={album} onChange={(e) => setAlbum(e.target.value)}>
              <option value="">Alle Ordner</option>
              {albums.map((a) => (
                <option key={a} value={a}>
                  {a || "(Hauptordner)"}
                </option>
              ))}
            </select>
          )}
          <button type="button" className={loupe ? "" : "on"} onClick={() => setLoupe(false)}>
            Raster
          </button>
          <button type="button" className={loupe ? "on" : ""} disabled={!current} onClick={() => setLoupe(true)}>
            Lupe
          </button>
          {!loupe && <input type="range" aria-label="Größe der Vorschaubilder" min={110} max={320} value={size} onChange={(e) => setSize(Number(e.target.value))} />}
          <button type="button" onClick={() => void refresh()}>
            Neu laden
          </button>
        </div>
      </header>

      {photos.length === 0 ? (
        <div className="osone-photos-empty">
          {failed
            ? "OSone antwortet gerade nicht."
            : listing === null
              ? "Bilder werden gesucht …"
              : listing.ok
                ? "In diesem Ordner liegen keine Bilder (JPG, PNG, WebP, GIF, AVIF)."
                : listing.message}
          {note && <div>{note}</div>}
        </div>
      ) : loupe && current ? (
        <div className="osone-photos-loupe">
          <div className="osone-photos-stage" onDoubleClick={() => setLoupe(false)}>
            {big ? <img src={big} alt={current.name} draggable={false} /> : <span>{preview ? current.name : "Bild wird geladen …"}</span>}
          </div>
          <div className="osone-photos-info">
            <b>{current.name}</b>
            <span>{current.album}</span>
            <span>{dateFmt.format(new Date(current.modified))}</span>
            <span>{megabytes(current.size)}</span>
            <span>
              {Math.min(selected, photos.length - 1) + 1} / {photos.length}
            </span>
          </div>
          <div className="osone-photos-strip" ref={strip}>
            {photos.slice(Math.max(0, selected - 40), selected + 41).map((p, i) => {
              const index = Math.max(0, selected - 40) + i;
              return (
                <button type="button" key={p.path} className={index === selected ? "selected" : ""} onClick={() => setSelected(index)}>
                  <Thumb photo={p} load={load} preview={preview} index={index} />
                </button>
              );
            })}
          </div>
        </div>
      ) : (
        <div className="osone-photos-grid osone-scroll" style={{ gridTemplateColumns: `repeat(auto-fill, minmax(${size}px, 1fr))` }}>
          {photos.map((p, index) => (
            <button
              type="button"
              key={p.path}
              className={index === selected ? "selected" : ""}
              style={{ height: size }}
              title={p.name}
              onClick={() => setSelected(index)}
              onDoubleClick={() => {
                setSelected(index);
                setLoupe(true);
              }}
            >
              <Thumb photo={p} load={load} preview={preview} index={index} />
            </button>
          ))}
        </div>
      )}

      <footer className="osone-photos-foot">
        {listing?.truncated ? "Es werden die ersten 3000 Bilder gezeigt. " : ""}
        Doppelklick oder Eingabe: Lupe · Pfeiltasten: blättern · Esc: Raster · Die Bilder werden nur gelesen.
      </footer>
    </div>
  );
}
